"""Built-in sample Short for --mock runs (no API keys; never uploaded). Facts checked against the NASA, NOAA and
Wikipedia pages listed in its sources (Dec 30 2026)."""

TOPIC = dict(title="What if a Carrington-level solar storm hit Earth today?", angle="mock sample")

CHAR = "a cartoon man with a big round head, short brown hair, round glasses and a blue hoodie"


def B(text, image, scene, motion="push_in", fx="none", sfx="none", grade="none", ch=False, mood="shocked"):
    return dict(text=text, image=image, scene=scene, motion=motion, fx=fx, sfx=sfx, grade=grade, has_character=ch, mood=mood)


SCRIPT = dict(
    title="What If a Carrington Solar Storm Hit Today?",
    character=CHAR,
    palette="fire",
    seed=1859,
    summary="In 1859 the biggest solar storm on record set telegraph offices on fire. Here is what the same storm could do to us today, minute by minute.",
    tags=["what if", "solar storm", "carrington event", "solar flare", "space weather", "CME", "geomagnetic storm", "power grid",
          "aurora", "science shorts", "off grid basics", "blackout", "sun"],
    pinned_comment="If the grid went down for a week, what would you miss first?",
    sources=[dict(title="NASA Science: Near Miss - The Solar Superstorm of July 2012", url="https://science.nasa.gov/science-news/science-at-nasa/2014/23jul_superstorm"),
             dict(title="NOAA SWPC: Coronal Mass Ejections", url="https://www.swpc.noaa.gov/phenomena/coronal-mass-ejections"),
             dict(title="Carrington Event (Wikipedia)", url="https://en.wikipedia.org/wiki/Carrington_Event")],
    beats=[
        B("What if the biggest solar storm ever recorded hit us tomorrow?",
          "one giant glowing orange sun with a huge looping solar flare bursting off its surface, deep black space", "sun", "push_in", "glow", "boom", "fire"),
        B("Eight minutes after the flare, its light reaches Earth.",
          "cartoon man on a porch at dawn squinting up at a blinding white flash in the sky", "character", "pull_out", "flash", "none", "warm", True, "shocked"),
        B("X-rays hit the upper atmosphere, and radios on the daytime side fizz into static.",
          "tall radio tower on a hill at sunset crackling with blue electric sparks", "radio_tower", "pan_up", "sparks", "glitch", "neon"),
        B("Within an hour, a blast of fast particles slams into satellites.",
          "a satellite with blue solar panels orbiting above Earth, glowing particles hitting it", "satellite", "pan_left", "sparks", "zap", "cool"),
        B("GPS starts to drift. Polar flights get rerouted.",
          "a small cartoon passenger jet flying over a snowy arctic landscape under a purple sky", "ice", "pan_right", "snow", "none", "ice"),
        B("But the real monster is still on its way.",
          "cartoon man looking worried at a dark sky with an orange glow on the horizon", "character", "push_in", "none", "riser", "night", True, "worried"),
        B("A billion-ton cloud of magnetized plasma.",
          "a gigantic orange and red plasma cloud racing through space toward a small blue planet", "earth_space", "push_in", "embers", "rumble", "fire"),
        B("About seventeen hours later, it smashes into Earth's magnetic field.",
          "blue Earth in space wrapped in glowing cyan magnetic field lines being hit by an orange plasma wave", "earth_space", "shake", "flash", "boom", "neon"),
        B("Northern lights glow as far south as the Caribbean.",
          "bright green and purple aurora curtains over palm trees on a tropical beach at night", "aurora_sky", "pan_up", "aurora", "shimmer", "neon"),
        B("In 1859, telegraph wires sparked and set some offices on fire.",
          "old wooden telegraph office at night with sparks flying from the telegraph machine", "power_lines", "push_in", "sparks", "zap", "warm"),
        B("Today, those currents surge into long power lines.",
          "high voltage power line towers at dusk with the cables glowing orange", "power_lines", "pan_left", "sparks", "zap", "fire"),
        B("Huge transformers could overheat, and city after city could go dark.",
          "city skyline at night with the window lights going out, dark blue sky", "city_dark", "pull_out", "none", "boom", "night"),
        B("Without power, water pumps stop, so taps can run dry.",
          "cartoon man in a dark kitchen holding a candle, looking at a dry faucet", "home_dark", "push_in", "dust", "none", "warm", True, "worried"),
        B("Replacing the biggest transformers can take many months, even years.",
          "giant electrical transformer on a truck at an industrial yard under orange floodlights", "power_lines", "pan_right", "none", "none", "warm"),
        B("Here's the twist: in July 2012, a storm just as strong blasted through Earth's orbit.",
          "one huge solar eruption shooting a bright plasma jet across dark space", "sun", "push_in", "embers", "riser", "fire"),
        B("If it had erupted about a week earlier, it would have hit us.",
          "blue Earth in space with a bright orange plasma cloud passing just behind it", "earth_space", "shake", "glow", "boom", "cool"),
        B("Follow for more what-ifs.",
          "cartoon man smiling and waving under a starry sky with a gentle aurora", "character", "pull_out", "stars", "none", "neon", True, "happy"),
    ],
)


def sample_script():
    import copy
    return copy.deepcopy(SCRIPT)
