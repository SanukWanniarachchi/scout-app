# How he's built

[← Back to Scout](../README.md)

<img src="../assets/readme/how.png" alt="Five steps. You ask, by voice or typing. He works out what 'this' is. Simple things follow his own rules on your PC, the rest goes to Claude. He answers or does it. He checks that it really happened, and tries another way when it didn't." width="100%">

## The ideas behind him

- **Your PC first.** His own rules handle the simple things at once. Claude is asked only for what they can't do.
- **Look before saying “done”.** After a click or an opened program he checks that it really happened. If not, he tries another way, at most three times.
- **No made-up proof.** A sentence Claude quotes only counts if it's really on the page. A line of code he wants to change has to be in your real file.
- **Every ability stands alone.** Thirty-three parts, each with its own memory. Changing one can't quietly break another.
- **Everything can be stopped.** Move the mouse or type, and his hands let go.

## The main pieces

| Piece | What it does | Where |
| :--- | :--- | :--- |
| **Body** | Stands, walks, hops, naps, travels by portal | `kettle.py`, `life.py` |
| **Place** | Finds the empty part of your window and stays off your text | `stands.py`, `blank.py` |
| **Ears** | Turns speech into text on your PC | `voice.py` |
| **Mind** | Rules first, then Claude | `verbs.py`, `mind.py`, `claude.py` |
| **Eyes** | Reads the window, finds what you mean, marks it | `page.py`, `selection.py`, `spot.py` |
| **Hands** | Clicks, types and chooses, then checks | `hands.py`, `steps.py` |
| **Cards** | The smoked glass, and an answer in the shape that fits | `cards.py`, `shapes.py` |
| **Memory** | Your bag, notes, talks and files | `store.py`, `library.py`, `facts.py` |

All of it is in `app/`. His drawings and movements are in `preview/`.

**Made with** Python 3.14, PyQt6, Whisper (small.en) for speech, Claude Code for the thinking, and Windows' own accessibility tools for reading and pressing buttons.

## How he's tested

- **More than 80 check scripts**, not part of this download, run on a pretend PC with a made-up clock, a made-up Claude and a clipboard of their own.
- **A storm** throws hundreds of actions at him in random order.
- **Rounds on a real screen** with real windows. The last one, on 31 December 2026: 339 good, 5 bad. One was a real fault, now fixed. Three were hiccups that passed when repeated. One is a known limit: marks that scroll into view appear only when the page rests.
