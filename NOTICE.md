# What the MIT licence covers, and what it doesn't

The MIT licence in `LICENSE` covers the viewer, the AI (`engine/*.c`), its trained network (`engine/rspk/true.net` and the settings beside it), the compiled duel engine (`engine/rspk/runner`, `engine.wasm`, `ram` and the rule tables in `data.xz`), the training scripts and the tools. The source of the duel engine isn't in this repo.

These parts belong to others. The MIT licence gives no rights to them:

* **Card names and texts** in `data.xz`, and all Pokemon names. They belong to Nintendo, Creatures, GAME FREAK and The Pokemon Company.
* **Card pictures.** They aren't in the repo. The viewer loads them from images.pokemontcg.io.

The tournament deck lists in `engine/*.txt` and `engine/rspk/decks.txt` were collected from public lists on Limitless, Giant Stump, Retro Library and the PTCG Archive.

A page or zip made with `release.py` contains the card texts, so this applies to it as well.

This is an unofficial fan project. The companies above have not made or approved it.
