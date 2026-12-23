"""A built-in sample storyboard so the whole renderer can be tested with no API key."""
import config
import script_engine as se

PASSAGES = [
    "Imagine you are falling into a black hole, feet first. Your watch keeps ticking, and nothing feels strange. But to a friend watching from far away, something that sounds impossible is happening. You slow down. You redden. You fade, and you never quite arrive.",
    "Two honest observers now tell two different stories about the same fall. You say you crossed the edge. Your friend says you never did. Physics does not let us shrug and call one of them confused, because both are reading their instruments correctly.",
    "That edge has a name, the event horizon. It is not a wall and not a surface. It is a boundary in spacetime, a line beyond which every possible path leads further inward, including the path that light itself would take.",
    "General relativity, the theory Einstein finished in nineteen fifteen, predicts this calmly. Gravity is not a force pulling on your watch. It is the shape of time and space, and near a massive object that shape is stretched so far that clocks disagree.",
    "We are not guessing about the clocks. Atomic clocks flown on aircraft have been compared with clocks left on the ground, and they disagreed by the amount relativity predicted. Satellite navigation has to correct for the same effect every single day.",
    "So the strange part is not that time bends. The strange part is what happens to information. Drop a book into a black hole. Every letter, every smudge and every atom carries a record. Where does that record go when the hole swallows it?",
    "In the nineteen seventies, Stephen Hawking found that black holes should not be perfectly black. Quantum theory says the horizon ought to glow very faintly, leaking energy away. Given enough time, a black hole would shrink and finally disappear.",
    "Here is the trap. The glow that Hawking calculated looks completely random. It seems to carry no memory of the book. If the hole evaporates and only random warmth remains, then the information has been destroyed, and quantum theory says that cannot happen.",
    "This is the information paradox, and it is not a puzzle about one strange object. It is a fight between our two best descriptions of nature. One of them, or our way of joining them, has to give up something it holds very dear.",
    "One proposal is that the information is never really inside. It is smeared across the horizon, like a picture stored on the surface of a hologram. It sounds like fiction, yet the mathematics behind holography has become a serious tool for theorists.",
    "Another proposal is more violent. Perhaps the horizon is not gentle at all, and an infalling traveller would meet a wall of intense energy. That keeps quantum theory safe, but it breaks Einstein's promise that nothing special happens at the edge.",
    "Recent theoretical work suggests the radiation may carry the information after all, hidden in subtle links between particles emitted far apart. The calculations are encouraging. They do not yet tell us, step by step, how a particular book gets back out.",
    "My view is that the paradox is the most valuable thing black holes have given us. A clean contradiction is rare. It tells us exactly where our knowledge tears, and it gives anyone patient enough a place to start pulling on the thread.",
    "So return to your fall. Your friend still sees you frozen at the edge, fading into red. You sail through and see the universe change behind you. Somewhere between those two stories is a rule we have not written yet. Which story would you trust, and why?",
]

SHOTS = {
    "title": dict(headline="You Never Actually Fall In", kicker="the information paradox"),
    "stat": dict(headline="Einstein's prediction", stat_value="1915", stat_label="general relativity completed"),
    "bars": dict(headline="Sample comparison", items=[dict(label="First", value=30, detail="units"),
                 dict(label="Second", value=75, detail="units"), dict(label="Third", value=120, detail="units")]),
    "flow": dict(headline="How the paradox forms", items=[dict(label="Matter falls", detail="carrying a record"),
                 dict(label="Horizon glows", detail="faint radiation"), dict(label="Hole shrinks", detail="slowly"),
                 dict(label="Record lost?", detail="the problem")]),
    "timeline": dict(headline="A century of trouble", items=[dict(label="1915", detail="Relativity"),
                     dict(label="1916", detail="First exact solution"), dict(label="1974", detail="Hawking radiation"),
                     dict(label="2019", detail="First shadow image")]),
    "versus": dict(headline="Two witnesses", items=[dict(label="The faller", detail="crosses without noticing"),
                   dict(label="The friend", detail="sees you freeze forever")]),
    "quote": dict(headline="The tear", quote="A clean contradiction tells us exactly where our knowledge tears.",
                  kicker="the thesis"),
    "orbit": dict(headline="The Paradox", kicker="what is at stake", items=[dict(label="Gravity"),
                  dict(label="Quantum theory"), dict(label="Information"), dict(label="Time")]),
    "wave": dict(headline="Two descriptions collide", items=[dict(label="Relativity", detail="smooth spacetime"),
                 dict(label="Quantum", detail="nothing is erased")]),
    "evidence": dict(headline="The suspects", items=[dict(label="Hologram", detail="stored on the surface"),
                     dict(label="Firewall", detail="a violent edge"), dict(label="Subtle links", detail="hidden in radiation")]),
    "scale": dict(headline="Zooming out", items=[dict(label="A book", detail="letters and atoms"),
                  dict(label="A star", detail="fuel and collapse"), dict(label="A horizon", detail="point of no return"),
                  dict(label="The universe", detail="every story")]),
}


def sample_board() -> dict:
    order = config.LAYOUTS
    scenes = []
    for i, passage in enumerate(PASSAGES):
        # each passage is followed by a recap-free companion passage to reach full length
        extra = PASSAGES[(i + 5) % len(PASSAGES)]
        shots = [se.Shot(layout=order[(i * 3 + j) % len(order)], **SHOTS[order[(i * 3 + j) % len(order)]])
                 for j in range(3)]
        scenes.append(se.Scene(narration=f"{passage} {extra}", shots=shots))
    outline = se.Outline(
        title="You Never Actually Fall Into a Black Hole", title_alternatives=["Where does the book go?"],
        thesis="The paradox is a gift.", hook_line=PASSAGES[0], thumbnail_text="NEVER FALLS IN",
        thumbnail_accent_word="NEVER", description="Self-test render of the video pipeline.",
        tags=["black holes", "physics"], beats=[])
    names = ["The Fall", "The Edge", "The Book", "The Trap", "The Suspects", "The Open Question"]
    return {"scenes": scenes, "outline": outline, "chapters": [names[i * len(names) // len(scenes)] for i in range(len(scenes))],
            "framework": "selftest", "hook_style": "selftest", "sources": [], "claims": []}
