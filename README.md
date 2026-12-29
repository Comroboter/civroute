# CivRoute

Navigation for [CivMC](https://civmc.net) on top of Xaero's World Map: rail lines, stations, nations, towns and turn-by-turn directions. The mod itself is still in testing and not released here yet.

For now this repository holds the **community rail lines**: lines that players found while riding and that are missing from the public rail map.

## Sharing a line

1. Ride the line once with the mod. It is recorded on your PC and shows up as a dashed green line.
2. Open the world map, right-click the line and choose **Share this line**.
3. Your browser opens a filled-in form. Check it and submit it. You need a GitHub account. If a line is too long for a link, the mod copies its data and you paste it into the form.
4. A script checks the line. After a person approves it, everyone with the mod sees it as a dashed pink line within a day.

**Nothing is uploaded on its own.** The mod only records on your PC, and only you decide what to share.

### What is shared

- The line, with its speed and the heights of both ends.
- How the ends connect: the rails go on, they end and you walk to the next ones, or nobody knows yet.
- The ways in that you have walked yourself, from the surface to the rail, for example through a cave.
- The `/dest` you had set, if the line starts or ends on another rail.

If the line leads to a rail that is not on the public map, its position is left out.

You can add to a line later. When you have found out more about one that is already on the map, right-click it and choose **Share what you found out here**.

### Before you share

- **Do not share secret or private tunnels and entrances.** Only share what anyone may use, or ask the owner first.
- Your submission is public and shows your GitHub name.
- Want a line removed? Open an issue with its name or coordinates. Owners can ask for this at any time.

## Reviewing (maintainers)

Every submission gets a comment that says in plain words what it contains, and what it would change on a line that is already known. Add the label `approved` to accept it. It is then added to [`community/lines.txt`](community/lines.txt) and the issue is closed. To reject it, just close the issue. To remove a line later, delete its row from the file.

## Format

One line per row, separated by tabs:

| Column | Meaning |
| --- | --- |
| id | number of the issue it came from |
| date | day it was added |
| speed | blocks per second |
| y start, y end | height of the rail |
| ends | sum of: `1` start and `2` end are close to the surface, `4` and `8` someone got in or out there, `16` and `32` the rails go on there |
| name | up to 40 characters, can be empty |
| points | `x,z x,z ...` |
| details | optional, see below |

Details are separated by spaces. Everything in them comes from someone who was there.

| Detail | Meaning |
| --- | --- |
| `start:rail:x,z,x,z` | the rails go on past the start, on the track that leads through these two points |
| `start:rail` | the same, but that track is not on the public map |
| `start:walk:x,y,z,x,z` | the rails end, the next ones are at `x,y,z` and lead through `x,z` |
| `start:stop` | the rails end |
| `in:x,y,z,x,y,z,n` | way in: position at the rail, position under the open sky, blocks between them |
| `in:...:dx,dy,dz.~dx,dy,dz` | the same with the path from the rail up, step by step. `~` marks ladders, shafts and water |
| `dest:words` | the `/dest` that was set, `none` for none. Always last, only valid from start to end |

`end:` works like `start:`. Older rows without details stay valid, and the mod skips details it does not know.

## About

Made by Comroboter with AI assistance (Claude). Unofficial, not affiliated with CivMC, Mojang or Microsoft.
