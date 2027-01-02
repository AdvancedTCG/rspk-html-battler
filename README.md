# RSPK HTML Battler

Play Pokemon TCG duels in your browser against a strong battle AI or a friend, on one device or online, or watch two AIs play each other. The cards are those from Ruby & Sapphire to Power Keepers (RSPK), with the duel rules of that time and 275 ready-made decks, 25 of them built by the AI itself.

You don't need the RSPK game or any ROM for this.

## Play it: the zip

1. Download `rspk-html-battler.zip` from the [latest release](../../releases/latest). Right-click it and choose **Extract All**.
2. Double-click **Play.html**. It opens in your browser, and nothing has to be installed.

It needs a new version of Chrome, Edge, Firefox or Safari on a computer. Card pictures come from the internet, unless the zip has a `cards` folder.

**Making the zip** (needs Python 3):

    python3 release.py                              release/rspk-html-battler.zip, about 1 MB
    python3 release.py --pictures A.zip B.zip       with card pictures (`ex1-1.webp`, ...), for playing offline

The page has everything in it: the cards, the decks, the duel engine as WebAssembly and the AI. It plays the same duels as the program below.

## How to play

1. Pick your deck, the rival's deck and the AI. Under "Decks in use" you can switch decks off, by kind (Limitless, other tournaments, built by the AI, theme, starter) or one by one. "True champion" is the strongest, and "Original game, easy level" is the gentlest.
2. On your turn, choose one of the listed moves. The viewer can also show what the AI would do in your place.
3. You can go back to an earlier decision and try something else.

## Play against a friend

**On one device:** choose "Two players, this device". The page covers the table and asks you to pass the device each time the other player has to choose. Switch "Hide the hands" off to play with open hands.

**Online:** choose "Online with a friend". One of you presses **Get a code** and sends the code, the other one types it under "Join a friend". Both pick a deck and press **Ready**.

* Both of you need the same version of the battler.
* If the connection drops, it comes back by itself. After a reload, press "Go on with the duel". Closing the tab ends the duel for you.
* You can ask to take back a move. The other player has to allow it.
* There is no game server. Your computers are connected directly, so your friend's computer can see your internet address (IP), as in most peer to peer games. Only finding each other goes through a free public service, [PeerJS](https://peerjs.com), and its relay helps when a network doesn't allow a direct connection.
* If that service is down, use "Connect with two texts instead": you send each other two long texts, for example in a chat.
* Both pages know all the cards and only hide them. Somebody who knows how can look at yours, so play with people you trust.

## Notes on a move

If the AI does something silly, write a note and press **Save this moment**. That makes a small file (a download, or in `runs/flags` with the server version), which you can pass on. Nothing is sent anywhere by itself. In a duel between two people this is possible when it has ended.

## If something goes wrong

| What you see | What to do |
|---|---|
| "This browser is too old for the battle engine" | Use a new version of Chrome, Edge, Firefox or Safari |
| "Nobody is waiting with that code" | Check the code. Your friend has to keep the page with the code open |
| "Your networks don't allow a connection" | Try another network for one of you, such as a phone's hotspot |
| "You have different versions" | Both download the latest release |
| Names but no card pictures | The pictures come from images.pokemontcg.io. Check the internet connection. If the zip has a `cards` folder, extract the whole zip and keep that folder next to `Play.html` |

A duel against the AI or on one device is lost when you close or reload the page. To get a newer version, download the latest release again.

## The AI

* A neural network looks at the whole table and says how likely each side is to win. It learned from duels that the AI played against itself.
* A planner tries many ways to play the turn, including the choices inside cards, and keeps the ones the network likes best.
* It then plays the best of them on, through the rival's reply and its own next turn, with several guesses at the hidden cards.

In best-of-five matches with random decks it beat the game's original AI about 94 times out of 100. It plays fast decks better than decks that need a long set-up.

## The version with a server, for testing

It also keeps your duels in `runs/played` and offers more AIs.

You need Windows 10 or 11 on a PC from about 2014 or newer, and an internet connection for the card pictures.

**Once:**

1. Right-click the Start button and open **Terminal (Admin)**. Type `wsl --install -d Ubuntu` and press Enter. This installs WSL, a free add-on from Microsoft that runs Linux programs.
2. Restart the PC. Open **Ubuntu** from the Start menu once, and choose a name and password when it asks.
3. On this page, press the green **Code** button, then **Download ZIP**. Right-click the downloaded file and choose **Extract All**.

**Every time:**

Double-click **Start viewer.cmd** in the extracted folder. Your browser opens the viewer after a few seconds. Keep the black window open while you play.

If Windows warns about the file, choose **More info**, then **Run anyway**.

**On Linux:** run `python3 viewer.py` and open http://localhost:8765. Only Python 3 is needed. Macs aren't supported.

If something goes wrong with this version:

| What you see | What to do |
|---|---|
| "The viewer needs WSL with Ubuntu" | Do the first two steps under "Once" again. `wsl -l -v` in Terminal should list Ubuntu with version 2. If it says 1, type `wsl --set-version Ubuntu 2` |
| The browser says it can't connect | Wait a few seconds and reload the page. The black window must still be open |
| "Address already in use" | The viewer is already running in another window. Close that one |

To get a newer version, download the ZIP again. Copy your `runs` folder over if you want to keep your saved duels.

## For maintainers

**After a new RSPK build:** `python3 engine/pack.py RSPK/build/ex`, then `python3 engine/web.py RSPK/build/ex` (needs clang, llvm and lld), then `python3 release.py`. `web/local.js` does in the page what `viewer.py` does on a PC, so a change in one usually belongs in the other too. `web/online.js` is the online play: both pages play the same duel from the same start number and only send each other their decisions. To use your own [PeerServer](https://github.com/peers/peerjs-server) for the codes, change `SERVICE` at its top.

| File or folder | What it is |
|---|---|
| `viewer.py`, `viewer.html` | The viewer: a small local web server and its page |
| `engine/rspk/` | The released engine and AI. `runner` is the duel code compiled for Linux, `data.xz` the card and rule tables, `true.net` and `true.json` the network and its settings, `start.json` the AI before it |
| `engine/*.c` | The AI and the runner. `brain.c` scores positions, `think.c` plans, `see.c` and `net.c` are the network, `chain.c` plays by rules, `host.c` runs the duels |
| `engine/pack.py`, `build.py` | Make a new `engine/rspk` from the RSPK repo: `make rspk` there, then `python3 engine/pack.py RSPK/build/ex` here |
| `engine/check.py` | Compares the engine with the real game code in a processor emulator. Needs `pip install unicorn`, and the engine folder that `build.py` makes, because it needs the whole game file |
| `engine/all.txt`, `limitless.txt` | Deck lists for tests: all 393 (the last 25 were built by the AI), and the 74 tournament decks |
| `rank.py`, `Rank the decks.cmd` | ELO ranking of all decks |
| `worker.py`, `Test worker.cmd` | Plays test jobs from `runs/worker` on all processor threads |
| `training/` | Makes jobs, trains the network, measures one AI against another. See its README |
| `rules.py`, `chains.py`, `lab.py` | The rule-based AIs from before the network. The viewer still offers some of them |

`runner` must fit `data.xz`: both come from the same RSPK build, and `pack.py` makes them together. This version is from RSPK commit `82676ad`, with two later changes: the Swoop! Teleporter fix and the clearer questions when damage moves. The RSPK repo is private, so others can change the viewer, the AI settings and the training, but not rebuild `engine/rspk`.

**What stays out of this repo:** ROMs, card scans, saved duels and personal details. `python3 tools/check_repo.py` finds ROMs and generated files. Turn on the check for every commit with `git config core.hooksPath .githooks`.

## Licence and credits

The viewer, the duel engine, the AI and its network are under the [MIT licence](LICENSE). It doesn't cover the card names, texts and pictures, which belong to others. See [NOTICE.md](NOTICE.md).

This is an unofficial fan project. It isn't connected to Nintendo, Creatures, GAME FREAK or The Pokemon Company.
