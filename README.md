# How fast are we going?

One real drive, 20 minutes long, in a car with six ways to know its own speed. Break some of them and choose how the car should decide what to tell the driver.

![A red car dashboard with a moving road. Cutting one cable sends three dials to zero, and the speed shown to the driver drops](docs/images/drive.webp)

**Try it:** download [`drive/index.html`](drive/index.html) and open it. It’s one file and works offline.

The speed, the bends and the map shape come from the recording. So does the best part: five minutes in, the GPS really does die for 53 seconds, and the motion sensor drifts off without it. Nobody broke those.

Then cut the wheel cable. Three readings fail at the same moment, and the “safe” choice of taking the middle one is wrong for minutes.

## The checkup

The drive was published twice, and the two copies don’t match. The other half of this project finds out how.

![The checkup app, comparing the speed in both copies of the drive](docs/images/checkup.webp)

A C++ program reads 7.5 million numbers in a few seconds. It turns out all 115 car signals are exactly the same, but the first copy’s clock was rounded so hard that only five different times are left in a 20-minute drive. You can click any reading to see how it’s stored, bit by bit, and write notes on what to do about it.

- **You never see half a result.** If the scanner is killed partway, nothing is shown, and the next try starts clean.
- **It can check itself.** One option breaks a copy in five ways on purpose. It has to find all five.
- **Everything is in SQLite**, with [ready-made queries](docs/QUERIES.sql).

## Run it

You need Python 3.13 and a C++17 compiler.

```sh
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python scripts/build_native.py --compiler g++
python run.py --workspace .runtime/demo --analyze publisher
python run.py --workspace .runtime/demo --port 8915
```

Then open http://127.0.0.1:8915. No compiler on Windows? `python scripts/fetch_windows_toolchain.py` downloads one and checks its fingerprint. The [runbook](docs/RUNBOOK.md) has the rest.

<details>
<summary><b>Good to know</b></summary>

- What you break is pretend, laid over the real readings. The original files are never changed.
- “How fast it really was” means the car’s own speedometer before you touched it.
- The recording doesn’t say which gear the car was in. The engine’s turns and the speed line up in five neat groups, so the gear is worked out from that.
- The car isn’t connected to anything. This only reads a recording.
- More: [how it’s built](docs/ARCHITECTURE.md), [how it was tested](docs/VALIDATION.md), [where the data comes from](docs/PROVENANCE.md). The first version, a Kalman filter you can play with, is in [`legacy/`](legacy).

</details>

## Checking it

```sh
python -m unittest discover -s tests
npm test
python scripts/qualify.py --output .runtime/results
```

The rules on the drive page are written twice, once in JavaScript and once in Python, and both have to give the same answers.

## Credit

Recording: Christian Kaiser, Alexander Stocker and Andreas Festl, [Vehicle CAN bus data](https://zenodo.org/records/2658168) and [the copy with GPS](https://zenodo.org/records/2661316), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Code: [MIT](LICENSE). Fonts: Oleo Script and Saira, under the SIL Open Font License.
