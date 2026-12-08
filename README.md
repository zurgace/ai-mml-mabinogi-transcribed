mmlTools-EN
===========

An English version of **MabiIcco**, the Mabinogi MML editor, that also installs and runs on Linux.

Ready-to-run downloads for Windows and Linux are published with [mabiscribe](https://github.com/zurgace/ai-mml-mabinogi-transcribed), a MIDI-to-MML tool, on its [Releases page](https://github.com/zurgace/ai-mml-mabinogi-transcribed/releases).


## Credit

MabiIcco and mmlTools are made by **Fourthline** (たんらる). The program is entirely their work: this fork only translates it into English and adds Linux and packaging support.

* Original project: https://github.com/fourthline/mmlTools
* Official site and downloads: https://fourthline.jp/mabiicco/

> **Japanese players / 日本のプレイヤーの方へ:** please use the original MabiIcco from Fourthline, not this fork.
> このリポジトリは英語版です。日本語版は本家をご利用ください: https://fourthline.jp/mabiicco/


## What is it?

* mmlTools is a set of tools for working with Mabinogi MML, and MabiIcco is the MML editor built on it.
* It makes MML that stays in sync when it is played in Mabinogi.
* Supports the piano update (including octave 0) and the song part.
* Tempo is set per score, so you don't need to set a tempo in each part.
* Has functions for adjusting the MML (playing time correction, etc.).
* Plays the score you write (not the MML string) as close as possible to how Mabinogi plays it, so you don't find out something is wrong only after taking it into Mabinogi.
* Supports 24 tracks.


## Install on Linux

For a prebuilt download that needs no Java or Ant, see the Linux steps in the [mabiscribe README](https://github.com/zurgace/ai-mml-mabinogi-transcribed#linux-ubuntu-arch-and-others). To build from this source instead:

`install.sh` builds MabiIcco and installs it for your user only, so it needs no root: the program goes in `~/.local/share/mabiicco`, the `mabiicco` command in `~/.local/bin`, and a MabiIcco entry in your app menu.

### Ubuntu

1. Install Java, Ant and Git:

   ```bash
   sudo apt install openjdk-21-jdk ant git
   ```

2. Download the source and install it:

   ```bash
   git clone https://github.com/zurgace/mmlTools-EN.git
   ```

   ```bash
   cd mmlTools-EN
   ```

   ```bash
   ./install.sh
   ```

3. Start **MabiIcco** from your app menu, or run `~/.local/bin/mabiicco` in a terminal (after you log in again, plain `mabiicco` works too).

### Arch Linux

1. Install Java, Ant and Git:

   ```bash
   sudo pacman -S --needed jdk21-openjdk ant git
   ```

   If you have another Java installed, `archlinux-java status` shows which one is the default. Java 17 or newer is needed.

2. Download the source and install it:

   ```bash
   git clone https://github.com/zurgace/mmlTools-EN.git
   ```

   ```bash
   cd mmlTools-EN
   ```

   ```bash
   ./install.sh
   ```

3. Start **MabiIcco** from your app menu, or run `~/.local/bin/mabiicco` in a terminal (Arch doesn't put `~/.local/bin` on your `PATH` by default).

### Update or uninstall

To update, run these in the `mmlTools-EN` folder:

```bash
git pull
```

```bash
./install.sh
```

To uninstall:

```bash
./install.sh --uninstall
```

### Linux notes

* Sound goes through the ALSA `default` device, which PipeWire or PulseAudio provides on a normal desktop.
* Settings are saved in `~/.mabiicco.config` (uninstalling keeps them).


## Install on Windows

MabiIcco for Windows comes in the mabiscribe download, next to mabiscribe itself.

1. Open the [mabiscribe Releases page](https://github.com/zurgace/ai-mml-mabinogi-transcribed/releases) and download `mabiscribe-windows.zip` from the newest release (while in beta, releases are marked **Pre-release**).
2. Right-click the zip, choose **Extract All...**, and extract it to a folder you own, such as `Documents` (not `Program Files`, where MabiIcco can't save its crash-recovery file).
3. In the extracted `mabiscribe` folder, open the `MabiIcco` folder and double-click `MabiIcco.exe`. You don't need to install Java: MabiIcco comes with its own.
4. If Windows says "Windows protected your PC", click **More info**, then **Run anyway**. This appears because the exe isn't code-signed.
5. For a desktop shortcut, right-click `MabiIcco.exe`, choose **Send to**, then **Desktop (create shortcut)**. On Windows 11, **Send to** is under **Show more options**.

To update, delete the old `mabiscribe` folder and extract the new zip in its place. Your settings are kept in `%USERPROFILE%\.mabiicco.config`.


## Instruments (DLS files)

MabiIcco plays your score with Mabinogi's own instruments, which come from the game's DLS files, `MSXspirit01.dls` to `MSXspirit05.dls`.

* On Windows they are in the `appdata\mp3` folder of your Mabinogi install, usually `C:\Nexon\Library\mabinogi\appdata\mp3`.
* On Linux, copy them from a Windows install, or from the same folder of Mabinogi running under Wine or Proton.

On first start, choose **Select DLS file** and pick them. Or choose **Use the built-in sound source** to use Java's generic instruments instead.


## Building from source

Needs a JDK (17 or newer) and Apache Ant.

* `ant jar` builds `MabiIcco.jar` in the repository root. Start it with `java -jar MabiIcco.jar`; it loads `lib/` from next to the jar.
* `ant test` runs the tests.
* `ant app-image` builds `dist/MabiIcco`, a copy of MabiIcco with its own Java runtime, for the system you run it on. On Windows that is `dist\MabiIcco\MabiIcco.exe`.
* The mabiscribe releases are built from this repository's `master` with `ant app-image`.
