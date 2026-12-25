# How it was tested

| What | How |
| --- | --- |
| The C++ scanner | Reads all 7,509,249 rows in 303 signals. A separate Python program that shares no code with it opens the original files and works out every count and range again. |
| Broken on purpose | One copy gets a missing reading, a repeated one, two out of order, a clock reset and a blank. All five have to be found, in the right places. |
| Crashes | The scanner is killed before it can publish. No half-finished result may show up, and the next try has to finish properly. |
| Losing its owner | If the app that started the scanner disappears, the scanner has to stop by itself. |
| Notes | Two people saving the same note: the second is refused, and their words stay in the box. |
| The drive page | Readings are checked against the recording. The four rules are worked out again by different code in Python, and both have to agree. |
| In the browser | A checkup is run from start to finish in Chromium, at desktop and phone width. Then the wheel cable gets cut on the drive page. |

Run `python scripts/qualify.py` for the scanner, crash and ownership rows.

## A bug worth remembering

The first Linux run hung for 30 seconds and failed, while Windows passed. The scanner had finished its work in about 7 milliseconds, but it couldn’t exit. A side thread was waiting for input through `std::cin`, which holds a lock that the program needs while shutting down. It now reads the pipe directly with `read`. Two tests keep that pipe open on purpose, so the bug can’t come back unnoticed.

## What this doesn’t show

It doesn’t show what happens in a power cut, whether the sensors in the car were right, or how it would work in a moving car.
