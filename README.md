# CivRoute

Navigation for [CivMC](https://civmc.net) on top of Xaero's World Map: rail lines, stations, nations, towns and turn-by-turn directions. The mod itself is still in testing and not released here yet.

For now this repository holds the **community rail lines**: lines that players found while riding and that are missing from the public rail map.

## Sharing a line

1. Ride the line once with the mod. It is recorded on your PC and shows up as a dashed green line.
2. Open the world map, right-click the line and choose **Share this line**.
3. Your browser opens a filled-in form. Check it and submit it. You need a GitHub account.
4. A script checks the line. After a person approves it, everyone with the mod sees it as a dashed pink line within a day.

**Nothing is uploaded on its own.** The mod only records on your PC, and only you decide what to share.

### Before you share

- **Do not share secret or private tunnels.** Only share lines that anyone may use, or ask the owner first.
- Your submission is public and shows your GitHub name.
- Want a line removed? Open an issue with its name or coordinates. Owners can ask for this at any time.

## Reviewing (maintainers)

Every submission gets a comment with the result of the check. Add the label `approved` to accept it. The line is then added to [`community/lines.txt`](community/lines.txt) and the issue is closed. To reject it, just close the issue. To remove a line later, delete its row from the file.

## Format

One line per row, separated by tabs: issue number, date, speed in blocks per second, height at the start, height at the end, stops (`1` start, `2` end, `3` both, `0` unknown), name, and the points as `x,z x,z ...`.

## About

Made by Comroboter with AI assistance (Claude). Unofficial, not affiliated with CivMC, Mojang or Microsoft.
