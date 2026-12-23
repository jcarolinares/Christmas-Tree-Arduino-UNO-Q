# 🎄 Interactive Christmas Tree

A Christmas tree made of 15 Modulino LED Matrix for the Arduino UNO Q. It plays animations and
carols, and reacts to its buttons, a web page and "Hey Arduino!".

## Hardware

- Arduino UNO Q
- 15 × Modulino LED Matrix, daisy-chained on the Qwiic connector, in rows of 1, 2, 3, 4 and 5.
  Number 1 is at the bottom, on the left or the right (choose it in Set up); count along each row from that side, then up, to number 15 at the top
- Modulino Buzzer and Modulino Buttons, on the same chain
- USB microphone on a USB-C hub

15 matrices draw much more current than one: check the supply before lighting them all for long.

The matrices don't need to hang in tidy rows: pictures fit in one matrix, and Santa, the donkey and
the Three Wise Kings travel by number, from 1 to 15.

## Install

Copy this folder to `~/ArduinoApps/interactive-christmas-tree` on the board, for example from a computer:

```bash
git clone https://github.com/jcarolinares/Christmas-Tree-Arduino-UNO-Q.git
scp -r Christmas-Tree-Arduino-UNO-Q arduino@<board address>:ArduinoApps/interactive-christmas-tree
```

Then run it from Arduino App Lab, or on the board with:

```bash
arduino-app-cli app start user:interactive-christmas-tree
```

The first start takes a few minutes, because it compiles the sketch.

## First set-up

New matrices all use address `0x39`, so they copy each other until each one has its own number.
Open `http://<board address>:7000`, go to **Set up** and press **Start numbering**. Then, for each matrix:

1. Connect it **alone**, with all other matrices unplugged. It shows a `?`.
2. Press the number you want. It changes to that number.
3. Write the number on its back and unplug it.

When all 15 have a number, press **Finish** and connect them together. The number is stored inside the
matrix (number 1 is address `0x51`, number 15 is `0x5F`), so this is done only once. If several matrices
ever show the same number, number them again: it works whatever address they had.

`0x53` and `0x5C` are also used by the Modulino Light and Pressure sensors: don't add those to the chain.

## Buttons

| Button | Press | Hold |
|---|---|---|
| A | Next animation | Change by itself on or off |
| B | Play or stop the song | Next song |
| C | Lights on or off | Santa's ride with a song |

## Voice

The app uses Arduino's Keyword Spotting brick with its built-in "Hey Arduino!" model. To use your own
Edge Impulse model, change `model` in `app.yaml` and `KEYWORD` in `python/main.py`.

In the Voice tab you choose what it does, which song it plays (or a random one) and whether Santa rides first.

## Code

- `python/animations.py`: all drawings. Add a function with `@tile` (one matrix) or `@scene` (whole tree) and it appears on the web page.
- `python/songs.py`: the carols, as text. More songs can be pasted on the web page as RTTTL ringtones; they are kept in `data/my_songs.json`.
- `python/main.py`: drawing loop, set-up, web API, voice and buttons.
- `sketch/sketch.ino`: sends frames to the matrices, plays notes, reads buttons, changes addresses.

## License

Created by Julián Caro Linares for Arduino/Qualcomm.

Licensed under [Creative Commons Attribution-ShareAlike 4.0 International](LICENSE) (CC BY-SA 4.0).
You can use, change and share this project, also commercially, if you give credit and share your
changes under the same license.
