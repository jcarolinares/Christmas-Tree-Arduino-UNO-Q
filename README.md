# 🎄 Smart Christmas Tree with the Arduino UNO Q 🎄

![Arduino UNO Q Christmas Tree](./assets/screenshots/unoq_christmas_tree.JPG)

A Christmas tree decoration that uses an Arduino UNO Q, a USB microphone and different Modulinos to make an interactive Christmas tree that can be turned on with the "Hey Arduino!" command and shows different animations in the multiple Modulino matrices while playing Christmas carols!!!

## Hardware

- 1x Arduino UNO Q
- 15 × Modulino LED Matrix (you can use fewer units by changing the code if needed!)
- 1x Modulino Buzzer
- 1x Modulino Buttons
- USB microphone
- USB-C hub to connect the microphone and power.


## Install

Open Arduino App Lab and import the project as a zip file.

Or via ADB/ssh copy this folder to `~/ArduinoApps/interactive-christmas-tree` on the board:

```bash
git clone https://github.com/jcarolinares/Christmas-Tree-Arduino-UNO-Q.git
scp -r Christmas-Tree-Arduino-UNO-Q arduino@<board address>:ArduinoApps/interactive-christmas-tree
```

Once you have the project on your board, click on run, after some compilation and set-up, the project will be running and you will see a web interface on your computer or cellphone.

## First set-up

1. Connect the USB Type-C hub to the type C port of the Arduino UNO Q, connect the power to the hub (the connector with a lightning symbol) and the USB of the Microphone to the hub.
2. Now connect first the Modulino Buttons to the Qwiic connector of the UNO Q.
3. Connect the Modulino Buzzer to the Qwiic connector of the Modulino Buttons.
4. Now it is time to connect and set-up the Modulino Matrices, follow the next section to do it.

![HUB Type-C set-up](./assets/screenshots/unoq_microphone_buttons.JPG)


### Matrices Set-up

All matrices use address `0x39` by default, so we need to change it to make sure each Modulino has its own address.
Open `http://<board address>:7000`, go to **Set up** and press **Start numbering**. Then, for each matrix:

1. Connect it **alone**, with all other matrices unplugged. It shows a `?`.
2. Press the number you want. It changes to that number.
3. Write the number on its back and unplug it.

![Matrices Set Up](./assets/screenshots/setup_matrices.png)

When all 15 have a number, press **Finish** and connect them together. The number is stored inside the
matrix (number 1 is address `0x51`, number 15 is `0x5F`), so this is done only once. If several matrices
ever show the same number, number them again: it works whatever address they had.

`0x53` and `0x5C` are also used by the Modulino Light and Pressure sensors: don't add those to the chain. You can always change the address by hand using the Advanced: Addresses mode.

Depending on the orientation of your board and the Modulinos across your tree (be creative!) you may want to change the direction of Matrix 1, which normally starts at the bottom part of the tree, right or left. Choose your direction to make sure the animations go the right way!


## How to use your new amazing Christmas Tree Decoration

The easiest way to configure and use your Christmas tree is to open the web interface available at: `http://<board address>:7000` on a computer, cellphone or tablet.

Once you open it the interface will look something like this:

![Christmas Tree Webpage](./assets/screenshots/general_interface.png)

### Animations tab

Inside the "Animations" tab you have multiple options, like putting different animations across the whole tree, the same animation in all the matrices or choose which animation to put matrix by matrix by clicking on it and then choosing the right animation. You can turn off and on the matrices, click on surprise me to put random animations and songs, activate an auto mode to change animations and choose the number of seconds for each change and even control the speed of the animations!

### Songs tab

Here you can play different Christmas songs, stop the one currently running or add new songs yourself using the RTTTL ringtone format!!!

![Christmas Tree Songs Tab](./assets/screenshots/songs_tab.png)

### Voice tab

The Christmas tree can be activated by saying "Hey Arduino!". In this tab you can enable or disable the microphone activation and what happens when you say the hot word. If you have a lot of false positives, move the confidence bar to the right!

![Christmas Tree Voice Tab](./assets/screenshots/voice_tab.png)


### Control the Christmas Tree using the Modulino Buttons:


| Button | Press | Hold |
|---|---|---|
| A | Next animation | Change by itself on or off |
| B | Play or stop the song | Next song |
| C | Lights on or off | Santa's ride with a song |



## Code

Most of the code is in the Microprocessor part of the board with Python as the backend and JavaScript and HTML for the web app front end. The microcontroller takes care of the animation frames, buzzer notes, and Modulino buttons control and makes sure everything is executed as fast as possible; most of these activities are Bridge callback functions.

A small diagram of the program:

![Diagram of the program](./assets/screenshots/christmas_tree_diagram_arduino_colors.png)

Some of the most important files and their purpose:

- `python/animations.py`: all drawings. Add a function with `@tile` (one matrix) or `@scene` (whole tree) and it appears on the web page.
- `python/songs.py`: the carols, as text. More songs can be pasted on the web page as RTTTL ringtones; they are kept in `data/my_songs.json`.
- `python/main.py`: drawing loop, set-up, web API, voice and buttons.
- `sketch/sketch.ino`: sends frames to the matrices, plays notes, reads buttons, changes addresses.


## License

Created by Julián Caro Linares for Arduino/Qualcomm.

The code was written with the help of the Claude Code integration inside Arduino App Lab. The whole original idea, behaviour, final code and quality assurance have been monitored, studied and changed by hand when needed by Julián Caro Linares to reach the code standards, documentation and human interaction the Arduino users deserve.

Licensed under [Creative Commons Attribution-ShareAlike 4.0 International](LICENSE) (CC BY-SA 4.0).
You can use, change and share this project, also commercially, if you give credit and share your
changes under the same license.
