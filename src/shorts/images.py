"""Shot illustrations for Shorts, all free.

Engine order (config shorts.images.engine):
  "sd"       stabilityai/sd-turbo run on the CPU with plain PyTorch (1-2 denoising steps, 512x896, fp16 weights
             upcast to fp32). Weights are downloaded once from Hugging Face and cached (GitHub actions/cache).
  "fallback" code-drawn stylised scenes (src/shorts/scenes.py), no model, never fails.
  "auto"     sd when torch/diffusers are installed, else fallback; any sd error -> fallback for the remaining shots.

The loader reads the safetensors files tensor by tensor (no mmap), so it also works on network filesystems
and in ~4 GB of RAM: the text encoder runs first (all prompts), is freed, then the UNet + VAE are loaded.
Every finished image is written to disk at once, so a run that stops (time budget) resumes where it left off.
"""
import gc
import json
import os
import struct
import time

from ..config import log

DEFAULT_MODEL = "stabilityai/sd-turbo"
FILES = ["model_index.json", "scheduler/scheduler_config.json", "tokenizer/*", "text_encoder/config.json",
         "text_encoder/model.fp16.safetensors", "unet/config.json", "unet/diffusion_pytorch_model.fp16.safetensors",
         "vae/config.json", "vae/diffusion_pytorch_model.fp16.safetensors"]


def sd_available():
    try:
        import torch  # noqa: F401
        import diffusers  # noqa: F401
        import transformers  # noqa: F401
        import accelerate  # noqa: F401
        return True
    except Exception:  # noqa
        return False


TAESD = "madebyollin/taesd"   # tiny VAE decoder (MIT licence): ~50x faster than the full VAE on a CPU
TAESD_FILES = ["config.json", "diffusion_pytorch_model.safetensors"]


def model_dir(model=DEFAULT_MODEL, download=True, files=None):
    """Local snapshot folder of the model (downloads the fp16 files once, ~2.5 GB)."""
    from huggingface_hub import snapshot_download
    kw = dict(allow_patterns=files or FILES)
    if os.environ.get("HF_TOKEN"):
        kw["token"] = os.environ["HF_TOKEN"]
    try:
        return snapshot_download(model, local_files_only=True, **kw)
    except Exception:  # noqa
        if not download:
            raise
    log.info("downloading %s (fp16 weights, about 2.5 GB, cached afterwards)", model)
    return snapshot_download(model, **kw)


_NP = {"F16": "float16", "F32": "float32", "I64": "int64", "I32": "int32"}


def iter_safetensors(path):
    """Yield (name, fp32 torch tensor) one at a time without memory-mapping the file."""
    import numpy as np
    import torch
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        hdr = json.loads(f.read(n))
        base = 8 + n
        for k, v in hdr.items():
            if k == "__metadata__":
                continue
            s, e = v["data_offsets"]
            f.seek(base + s)
            if v["dtype"] == "BF16":
                raw = np.frombuffer(f.read(e - s), dtype=np.uint16).astype(np.uint32) << 16
                a = raw.view(np.float32).reshape(v["shape"])
            else:
                a = np.frombuffer(f.read(e - s), dtype=_NP[v["dtype"]]).reshape(v["shape"])
                a = a.astype(np.float32) if a.dtype == np.float16 else a.copy()
            yield k, torch.from_numpy(a)


def _load(cls, folder, weights, transformers_cfg=None):
    from accelerate import init_empty_weights
    from accelerate.utils import set_module_tensor_to_device
    if transformers_cfg is not None:
        with init_empty_weights():
            m = cls(transformers_cfg)
    else:
        with init_empty_weights():
            m = cls.from_config(cls.load_config(folder))
    names = dict(m.named_parameters()); names.update(dict(m.named_buffers()))
    for k, t in iter_safetensors(weights):
        for cand in (k, k.split(".", 1)[-1], "text_model." + k):  # transformers versions differ in the prefix
            if cand in names:
                set_module_tensor_to_device(m, cand, "cpu", value=t)
                break
    left = [n for n, p in m.named_parameters() if p.device.type == "meta"]
    if left:
        raise RuntimeError(f"{len(left)} weights missing in {weights}, e.g. {left[:3]}")
    return m.eval()


def encode_prompts(mdir, prompts):
    import torch
    from transformers import CLIPTextConfig, CLIPTextModel, CLIPTokenizer
    tok = CLIPTokenizer.from_pretrained(os.path.join(mdir, "tokenizer"))
    te = _load(CLIPTextModel, None, os.path.join(mdir, "text_encoder", "model.fp16.safetensors"),
               transformers_cfg=CLIPTextConfig.from_pretrained(os.path.join(mdir, "text_encoder")))
    out = []
    with torch.no_grad():
        for p in prompts:
            ids = tok(p, padding="max_length", max_length=tok.model_max_length, truncation=True, return_tensors="pt").input_ids
            out.append(te(ids)[0])
    del te; gc.collect()
    return out


def generate_sd(jobs, cfg_img, budget_end=None, model=DEFAULT_MODEL):
    """jobs: list of (prompt, out_path, seed). Writes PNGs; returns number done. Stops early at budget_end."""
    import numpy as np
    import torch
    from diffusers import AutoencoderKL, AutoencoderTiny, EulerDiscreteScheduler, UNet2DConditionModel
    from PIL import Image
    jobs = [j for j in jobs if not os.path.exists(j[1])]
    if not jobs:
        return 0
    threads = int(cfg_img.get("threads") or 0) or os.cpu_count() or 2
    torch.set_num_threads(threads)
    t0 = time.time()
    mdir = model_dir(model)
    embs = encode_prompts(mdir, [j[0] for j in jobs])
    unet = _load(UNet2DConditionModel, os.path.join(mdir, "unet"), os.path.join(mdir, "unet", "diffusion_pytorch_model.fp16.safetensors"))
    if cfg_img.get("vae", "taesd") == "taesd":
        tdir = model_dir(TAESD, files=TAESD_FILES)
        vae = _load(AutoencoderTiny, tdir, os.path.join(tdir, "diffusion_pytorch_model.safetensors"))
    else:
        vae = _load(AutoencoderKL, os.path.join(mdir, "vae"), os.path.join(mdir, "vae", "diffusion_pytorch_model.fp16.safetensors"))
    sched = EulerDiscreteScheduler.from_pretrained(mdir, subfolder="scheduler")
    w, h = int(cfg_img.get("width", 512)), int(cfg_img.get("height", 896))
    steps = int(cfg_img.get("steps", 1))
    log.info("sd-turbo loaded in %.1fs (%d threads); %d images, width %d, %d step(s)", time.time() - t0, threads, len(jobs), w, steps)
    done = 0
    for job, emb in zip(jobs, embs):
        prompt, path, seed = job[:3]
        h = int(job[3]) if len(job) > 3 and job[3] else int(cfg_img.get("height", 896))
        if budget_end and time.time() > budget_end:
            break
        t1 = time.time()
        g = torch.Generator().manual_seed(int(seed))
        sched.set_timesteps(steps)
        lat = torch.randn((1, 4, h // 8, w // 8), generator=g) * sched.init_noise_sigma
        with torch.no_grad():
            for t in sched.timesteps:
                inp = sched.scale_model_input(lat, t)
                noise = unet(inp, t, encoder_hidden_states=emb).sample
                lat = sched.step(noise, t, lat, generator=g).prev_sample
            img = vae.decode(lat / vae.config.scaling_factor).sample
        arr = ((img[0].clamp(-1, 1) + 1) * 127.5).permute(1, 2, 0).round().to(torch.uint8).numpy()
        tmp = path + ".tmp.png"
        Image.fromarray(np.ascontiguousarray(arr)).save(tmp)
        os.replace(tmp, path)
        done += 1
        log.info("image %s (%.1fs)", os.path.basename(path), time.time() - t1)
    del unet, vae; gc.collect()
    return done


def shot_prompt(beat, script, style):
    subj = beat.get("image", "").strip().rstrip(".")
    char = script.get("character", "")
    if beat.get("has_character"):
        if char and char.lower() not in subj.lower():
            subj = f"{subj}, {char}"
        if not any(k in subj.lower() for k in ("close-up", "close up", "portrait")):
            subj = "medium close-up, " + subj  # small faces come out distorted at 512 px
    return f"{subj}, {style}"


def make_images(script, out_dir, cfg, engine=None, budget_end=None):
    """Create out_dir/shotNN.png for every beat. Returns dict(engine=..., missing=n, per_shot={i: engine})."""
    from .scenes import draw_scene
    sh = cfg["shorts"]; ic = sh.get("images", {})
    engine = engine or ic.get("engine", "auto")
    os.makedirs(out_dir, exist_ok=True)
    beats = script["beats"]
    paths = [os.path.join(out_dir, f"shot{i:02d}.png") for i in range(1, len(beats) + 1)]
    seed0 = int(script.get("seed", 7))
    used = {}
    meta_p = os.path.join(out_dir, "images.json")
    if os.path.exists(meta_p):
        used = {int(k): v for k, v in json.load(open(meta_p)).get("per_shot", {}).items()}
    want_sd = engine == "sd" or (engine == "auto" and sd_available())
    if want_sd:
        hc = ic.get("character_height", 640)  # character shots a bit less tall: fewer duplicated heads
        jobs = [(shot_prompt(b, script, sh.get("image_style", "")), p, seed0 * 100 + i, hc if b.get("has_character") else ic.get("height", 768))
                for i, (b, p) in enumerate(zip(beats, paths), 1)]
        try:
            generate_sd(jobs, ic, budget_end=budget_end, model=ic.get("model", DEFAULT_MODEL))
            for i, p in enumerate(paths, 1):
                if os.path.exists(p) and i not in used:
                    used[i] = "sd-turbo"
        except Exception as e:  # noqa
            if engine == "sd":
                raise
            log.warning("image model failed (%s); using code-drawn scenes for the remaining shots", str(e)[:300])
            want_sd = False
    missing = [i for i, p in enumerate(paths, 1) if not os.path.exists(p)]
    if missing and want_sd and budget_end and time.time() > budget_end:
        json.dump({"per_shot": used}, open(meta_p, "w"))
        return dict(engine="sd-turbo", missing=len(missing), per_shot=used)
    for i in missing:
        b = beats[i - 1]
        im = draw_scene(b.get("scene", "earth_space"), b, seed=seed0 * 100 + i, palette=script.get("palette"))
        im.save(paths[i - 1]); used[i] = "drawn"
    json.dump({"per_shot": used}, open(meta_p, "w"))
    kinds = set(used.values())
    return dict(engine="sd-turbo" if kinds == {"sd-turbo"} else "drawn" if kinds == {"drawn"} else "mixed", missing=0, per_shot=used)
