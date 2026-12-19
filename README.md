# LED Show Maker for K16 and K8 controllers

Design a light display in real measurements, see what to buy, animate it, test it live over Art-Net, then export it to the
SD card of a K16 or K8 pixel controller. It runs in your browser and writes the controller's `.led` files directly, so you
don't need LedMagic or Windows.

![Animating a front yard with a tree, star, candy canes and arches](screenshots/animate.png)

- **Design any shape:** trees, rooflines, windows, arches, stars, matrices, icicles, or a path you draw yourself
- **Plan the build:** LED counts, power supplies, controllers, feed wires, fuses and a port-by-port wiring list
- **Animate it** with clips and layers, aimed at all of the display or just some shapes
- **Make your own clips** with a motion builder, by painting the lights, or from a picture, GIF or video
- **Test it live** over Art-Net before you touch the SD card
- **Export** `.led` card files, and import them again later

Contents: [Run it](#run-it) · [Quick start](#quick-start) · [Design](#1-design-your-display) · [3D view](#move-around-the-3d-view) ·
[Animate](#2-animate-it) ·
[Make your own clips](#make-your-own-clips) · [Build plan](#3-check-the-build-plan) · [Live test](#4-test-it-live-over-art-net) ·
[SD card](#5-put-it-on-the-sd-card) · [Controllers](#which-controllers-work)

## Run it

You need [Docker](https://docs.docker.com/get-docker/).

```
git clone https://github.com/kjcsg/K16-and-K8-Artnet-LED-Controller-Show-Maker.git
cd K16-and-K8-Artnet-LED-Controller-Show-Maker
docker compose up -d --build
```

Open http://localhost:7810. Shows and exports are kept in the `data` Docker volume.

The app has no login. Run it on your home network and don't expose it to the internet.

To update, run `git pull` and then `docker compose up -d --build`. Older shows open with a tree design that matches their
old settings and play exactly as before. Enter the tree's real height and width in the Design tab to get useful plan numbers.

## Quick start

1. Click **New**, name the show and pick a starting point: an example, the design you have open, or nothing.
2. In **1. Design**, add shapes, type in their sizes and choose the LEDs.
3. In **2. Animate**, add programs and clips.
4. In **3. Build plan**, see what to buy and how to wire it.
5. Click **Live test** to play it on the real lights, or **Export for SD card** to make the card file.

Everything saves by itself. Use the arrows in the header, or Ctrl+Z and Ctrl+Y, to undo and redo.

## 1. Design your display

![Designing a house front, with data wiring and power taps shown](screenshots/design.png)

**Add a shape** from the list on the left. There are straight lines, arches, circles, rectangles, stars, hearts, candy canes,
spirals, trees, matrices, curtains and icicles, starbursts, balls and boxes. For anything else, choose **Custom path** and
click points in the view. Each click shows the length so far. Press Enter or double-click to finish.

**Set the size** on the right, in feet, inches, metres or centimetres. Pick the unit at the bottom left.

**Move a shape** by dragging it, or by dragging a coloured arrow to move it in one direction. Switch to **Turn shape** to rotate
it with the same handles. You can also type exact positions and angles. **Snap** keeps things on a small grid.

**Choose the LEDs.** The list has common pixel strings and strips with typical voltage, spacing, colours and power. If yours differ, click
**Change these values** to make your own type with its voltage, power, RGB or RGBW, spacing, pixels per string and more.

**Choose how many LEDs.** **Fit to the length** works out the count from the size and the LED spacing. **Set the number**
spreads a fixed count over the shape instead.

**Wiring.** Shapes get ports in list order, and you can override this for each shape:

| Setting | What it does |
|---|---|
| First port | Puts the shape on a port you pick |
| Strings per port | How many strings of a tree, matrix or curtain share one port |
| How strings are joined | See the next section |
| Power taps go | At the same end as the port, which is the easiest to reach, or where data enters each string |
| Pixels between power taps | How many pixels one power connection feeds. 0 uses the usual number for the LED type |
| Continue from the shape above | Joins this shape to the end of the previous one on the same port |
| Data enters at the other end | Flips the direction |

### Join strings and see the wiring

![A curtain with strings joined in pairs, showing data direction and power taps](screenshots/wiring.png)

**How strings are joined** sets the wiring for a whole tree, matrix or curtain. Each choice has a small picture in the app:

| Choice | What it means |
|---|---|
| One string per port | Every string has its own port |
| Up one, down the next | The end of one string connects to the string beside it, which is flipped. Data goes up one and down the next |
| End to start | Every string faces the same way, so a data wire runs back from the end of one to the start of the next |
| Split from one port | One port feeds several strings at once, and they all show the same picture |

Use **Strings per port** to set how many strings are in each chain. Flipping a string changes its wiring, not the picture.

To join strings one at a time, click **Join strings** above the 3D view:

1. Click a yellow end, where data leaves a string.
2. Click an end of the next string. Data goes in at the end you click, so click its far end to flip it. It can belong to another shape.
3. Click a green end to cut a join, or to flip a string that isn't joined to anything before it.

Zoom in, or use the **Top** view, if the ends are close together. **Undo** works here too.

Tick **Data wiring** and **Power taps** to draw the wiring over the dimmed lights:

| Mark | What it means |
|---|---|
| Number in a circle | Run a data wire from that port to here. The same number on two strings means one port feeds both |
| Coloured line with an arrow | A string and its data direction. Each port has its own colour |
| Yellow line | A join. Connect data and ground only, because the next string has its own power |
| Yellow and red lines | A join that also passes power on. Connect all the wires |
| Dashed purple line | Strings split from one port |
| Red bolt with amps | A wire straight from the power supply to this spot |

Point at a string to highlight its port and see where its data and power come from.

The app adds a power tap before too many pixels share one. With *Up one, down the next*, the taps for both strings go at the end near
the port, so you don't need to run power to the far end. Keep the grounds of every string and supply joined.

### Move around the 3D view

| | Mouse | Touch | Keys (click the view first) |
|---|---|---|---|
| Rotate | Drag | One finger | Arrows |
| Pan | Right-drag or Shift-drag | Two fingers | Shift + arrows |
| Zoom | Wheel, towards the pointer | Pinch | + and - |
| Tilt | Alt-drag | Twist | Q and E |
| Move | | | W A S D |
| Show everything | **Fit** button | **Fit** button | F |

The buttons above the view pick what a plain drag does, and jump to the front, side, top or 3D view. Click
**Perspective** to switch to **Flat** and back. **Spin** turns the display slowly.

- **Perspective** shows depth like your eye does, so closer lights look bigger.
- **Flat** draws everything at one scale, like a blueprint. It's handy for lining things up.

## 2. Animate it

![Animating a house front with a different clip on each part](screenshots/house.png)

A show is a list of **programs**, in the order the controller plays them. A program is a list of **clips** that play one after
another and then loop. Each clip is an effect (spiral, twinkle, chase, snow, fire, meteors and more) with its own colours, length and
fade-in.

- **Lights:** choose which shapes a clip plays on.
- **Use only some strings or pixels:** limit a clip to a range of strings, and to a start and end pixel on each one.
- **Spread the effect:** run it on each shape separately, across the whole picture as seen from the front, around the whole
  design, or along each string.
- **Play at the same time as the clip above:** turns a clip into a layer. Use it to give the star its own effect while the tree does
  something else. A layer can cover what is underneath or add its light to it.

Colours have a separate white slider for the white LED in RGBW pixels.

### Make your own clips

Pick one of these under **Make your own** in a clip's effect list. The designer opens on the 3D view. Click **Done** to go back.

| | How it works | Good for |
|---|---|---|
| **Motion builder** (assisted) | You place pieces and say where they start and end. The app works out the motion between | Anything that moves |
| **Paint by hand** (fully manual) | You colour the lights yourself, one frame at a time | Full control of every light |
| **Picture, GIF or video** (import) | You import a file, then place, size and rotate it | Logos, text, flames, ready-made animations |

#### Motion builder

![Motion builder with a moving ornament, a band and sparkles](screenshots/motion.png)

1. Choose **Add a piece**: a ball, ring, band, stripes, bar, sparkles or background colour. It comes with a simple motion.
2. Pause, move the time slider, then drag the piece to where it should be at that moment. Yellow dots size it and the blue dot turns it.
3. Each change makes a dot on the timeline below the view. Drag a dot to change its time, or click an empty spot to add one.

Colour, size and brightness can change over time too. Set the trail, soft edge and what happens after the last dot further down the panel.

#### Paint by hand

![Painting a tree by hand](screenshots/paint.png)

Drag over the lights to colour them, or colour a whole string or shape with one click. Drag with the right button to look around.
**Copy frame** starts the next frame from the current one, and **Shift** moves the painting along the strings, which makes
quick chases. Set how long each frame shows, and whether frames jump or fade. Lights you leave unpainted show the layer underneath.

#### Picture, GIF or video

![Placing a heart picture on a matrix](screenshots/picture.png)

Choose a file, then drag it into place, pull a yellow corner to size it, and use the blue dot to turn it. It can also drift, repeat
across the display, or let the layer underneath show through its dark parts. Files can be up to 300 MB, and the first 2 minutes of a
video are used, without sound. Bold shapes work best.

**Seen from** sets which side the motion builder and pictures are laid out on: the front, the side, above, or wrapped around the display. When strings
share one wire, the picture is laid out on the strings nearest that side, and repeats on the strings they share with.

**Save to My clips** keeps any clip under a name, and **My clips** adds it to any show. Painted clips only fit the design they were painted on.

### Test your strings

Add a clip and choose **String tester**. It lights one port at a time in a solid colour, red/green/blue/white, a fill, or a
single moving dot. Strings split from the same port light together. If the colours come out wrong, use the "red, green, blue, white"
pattern and change **Colour order** in the Design tab until they match.

## 3. Check the build plan

![The build plan with LED counts, power supplies and wiring](screenshots/plan.png)

The **Build plan** tab adds up the whole design:

- LEDs, length, watts and amps for each shape
- What to buy: strings or reels, power supplies and controllers
- Power feeds, wire gauge, voltage drop and fuse size
- Where to connect power: the string, the pixel and the amps for every tap
- Which shape, string and LED range goes on each port, in wiring order, with flipped strings marked

Set the brightest level you'll run, how much spare supply capacity you want, the distance from the supply to the lights, and a supply size if you
already own some. **Download CSV** opens in any spreadsheet.

The numbers are estimates from typical LED specs. Measure a real string before you buy supplies, fuse every feed, and have mains
wiring done by someone qualified.

## 4. Test it live over Art-Net

![The live test window](screenshots/live.png)

**Live test** sends the open program to the controller over your network. Edits, pauses and jumps show up on the lights as you make them.

Set up the controller first. These steps come from the K16 manual:

1. Take the SD card out. The controller only goes online without a card.
2. Connect its **NET IN** socket to your network. Wired is best for both the controller and the computer running the app.
3. Hold **SET** while you power it on, until the screen shows **H** and a number. **MODE** moves between settings, **Speed +** and
   **Speed -** change them, and **SET** saves.

| Screen | Meaning | Set it to |
|---|---|---|
| H | Points per port | The value the app shows: H170, H340, H510, H680 or HA20 |
| C | Last part of the controller's IP address | Any free address on your network, such as C192 for 192.168.1.192 |
| d | Channels per universe | d510, to match the app |
| F | The most universes the controller will use | Leave at the default, F256 |

**What F means.** Art-Net sends light data in blocks called universes. With d510, one universe holds 170 RGB pixels. The F setting is
the limit on how many universes can be used in total: F008, F016, F032, F064, F096, F128, F192 or F256. F256 allows 256 universes, or
43,520 RGB pixels.

It's only a limit. It doesn't change brightness or speed, and a high value is fine for a small display. If F is too low, the lights past the limit won't
get any data. To work out what you need, multiply the ports by the universes for each port:

| Points per port | Universes per port | 8 ports | 16 ports |
|---|---|---|---|
| H170 | 1 | 8 | 16 |
| H340 | 2 | 16 | 32 |
| H510 | 3 | 24 | 48 |
| H680 | 4 | 32 | 64 |
| HA20 | 6 | 48 | 96 |

The limit covers every controller chained on the same network line, so add them up. Four K16s at H680 use all 256.

The first three parts of the address must match your network. If several controllers are chained from **NET OUT** to
**NET IN**, only the first one needs setting up.

Then in the app:

1. Click **Live test** and type the controller's IP address.
2. Click **Test strings** to light one port at a time and check the wiring.
3. Click **Start** to play the open program. The button in the header shows **Live** while it's sending.
4. Click **Stop** to turn the lights off. It also stops by itself about 90 seconds after the page is closed, unless you tick
   **Keep playing when this page is closed**.

Nothing lighting up? Art-Net has no replies, so the app can't tell whether the lights got the data. Check that:

- the SD card is out and the IP address is right
- the H and d values match what the app shows
- the controller and the computer running the app are on the same network, with no firewall blocking UDP port 6454
- the first universe is 0 (under **More options**). Some other controllers count from 1

The app sends standard Art-Net, so other Art-Net pixel controllers may work for live testing too. Universes are numbered in port
order, with the same number for every port.

## 5. Put it on the SD card

1. Click **Controller** and pick your model, port size and frame rate.
   **Port size** 512 plays faster. Use 1024 only if a port has more than 512 RGB or 384 RGBW pixels.
2. Click **Export for SD card** and download the file.
3. Format the card as FAT32. Do this every time, because the controller needs the file stored in one piece.
4. Copy the `.led` file onto the card. If you got a zip, unzip it first. With more than one controller there is a folder for each
   one's card.
5. Put the card in, power on, and set the speed the app shows.

The frame rate is set on the controller, not in the file. On the K16 each frame takes about (100 - speed) x 5 ms, so speed 95 is 40
frames per second.

### Import a .led file

A `.led` file holds only finished frames, not your design or effects. Exports from this app carry a small tag, and the app keeps a
copy of the show in its data folder, so importing one on the same install reopens the whole show. Any other file comes
in as recorded frames that you can trim, reorder and fade.

## Which controllers work

| Option | Ports | SD card | Live Art-Net |
|---|---|---|---|
| K16 | 16 | Works. Tested on a CANRIA K16 ARTNET+DMX (LedMagic model K-16000-ALL) | Built from the manual, not yet tested on a controller |
| K8, one file per program | 8 | Not tested on a K8. The layout matches 8-port files exported by LedMagic | Not tested |
| K8, single card file | 8 | Not tested on a K8. Try it if the other K8 option doesn't play | Not tested |

Designs that need more than one controller export a file for each, but playing several from SD cards in step hasn't been tested.

If you try any of these, please open an issue and say what worked or what the controller did.

Other controllers may work from SD card if their software is LedMagic and their card files start with `xbltk` or `xhmx`.
Controllers that use LedEdit files, such as the T-1000S, are not supported.

## For developers

`app/` is a FastAPI server with a plain JavaScript front end and no build step. Run the checks, which need no hardware:

```
docker build -t led-show-maker -f app/Dockerfile .
docker run --rm -v ./tests:/tests:ro led-show-maker python /tests/test_app.py
```

[FORMAT.md](FORMAT.md) describes the `.led` format. It was worked out by reverse engineering LedMagic so that other software can write
these files. This project isn't affiliated with the makers of these controllers or of LedMagic.

## License

[MIT](LICENSE)
