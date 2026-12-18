# Tree Show Maker

A web app for designing LED tree shows and exporting them to the SD card of a K16 or K8 pixel controller.
It writes the controller's `.led` files directly, so you don't need LedMagic or Windows.

![Tree Show Maker](screenshot.png)

- Build programs from clips (spirals, twinkles, meteors, fire, snow and more), with fades between them
- Live preview of the tree, drawn from the same renderer as the export
- True RGBW support, including the white LED, and plain RGB
- String tester clip that lights one port at a time
- Import `.led` card files, either to reopen your own shows or to reuse other programs as recordings

## Run it

You need [Docker](https://docs.docker.com/get-docker/).

```
git clone https://github.com/kjcsg/tree-show-maker.git
cd tree-show-maker
docker compose up -d --build
```

Open http://localhost:7810. Shows and exports are kept in the `data` Docker volume.

The app has no login. Run it on your home network and don't expose it to the internet.

## Which controllers work

Pick yours under **Tree settings > Controller**.

| Option | Ports | Status |
|---|---|---|
| K16 | 16 | Works. Tested on a CANRIA K16 ARTNET+DMX (LedMagic model K-16000-ALL) |
| K8, one file per program | 8 | Not tested on a K8. The layout matches 8-port files exported by LedMagic |
| K8, single card file | 8 | Not tested on a K8. Try it if the other K8 option doesn't play |

If you try a K8, please open an issue and say which option played, or what the controller did.

Other controllers may work if their software is LedMagic and their card files start with `xbltk` or `xhmx`.
Controllers that use LedEdit files, such as the T-1000S, are not supported. Neither is live Art-Net output.

## Set up your tree

In **Tree settings**:

- **Port size:** 512 plays faster. Use 1024 only if a port has more than 512 RGB or 384 RGBW pixels.
- **LED type and colour order:** choose RGB or RGBW to match your LEDs. If colours come out wrong, run the string tester
  with the "red, green, blue, white" pattern and pick the order that fixes it.
- **Ports used**, **seeds per string** and **strings on each port**. A port can drive two strings on opposite sides of the tree.

The frame rate is set on the controller, not in the file. On the K16 each frame takes about (100 - speed) x 5 ms,
so speed 95 is 40 frames per second. The app shows the speed to use.

## Copy a show to the SD card

1. Click **Export for SD card** and download the file.
2. Format the card as FAT32. Do this every time, because the controller needs the file stored in one piece.
3. Copy the `.led` file onto the card. For the one-file-per-program option, unzip the download first and copy every `.led` file.
4. Put the card in the controller, power it on and set the speed.

## Test your strings

Add a clip and choose **String tester**. It lights one port at a time in a solid colour, red/green/blue/white, a fill, or a
single moving dot. Set the first and last port to the same number to stay on one port. Strings wired to the same port
always light together.

## Import a .led file

A `.led` file holds only finished frames, not effect settings. Exports from this app carry a small tag, and the app keeps a
copy of the show in its data folder, so importing one on the same install reopens the show with every setting. Any other file
comes in as recorded frames that you can trim, reorder and fade.

## How the format works

See [FORMAT.md](FORMAT.md). It was worked out by reverse engineering LedMagic so that other software can write these files.
This project isn't affiliated with the makers of these controllers or of LedMagic.

## License

[MIT](LICENSE)
