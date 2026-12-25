# tomCam

**An accessible, AI-powered instant camera for creative independence.**

tomCam is a custom-designed, 3D-printed camera that combines AI-generated images,
accessible physical controls and instant printing in a single device.

The project aims to make creative image generation more accessible to people
with physical disabilities, particularly those who may have difficulties drawing
or using conventional input devices.

Users can turn their ideas into images and print them as physical stickers —
for example, for letters, envelopes, greeting cards or Christmas cards.

The goal is simple: **make creating and sharing images possible without relying
on traditional drawing or computer interaction.**

---

## Project Overview

<!-- Replace with a project photo -->
<p align="center">
  <img src="docs/images/tomcam.jpg" alt="tomCam prototype" width="65%">
</p>

### Core Features

- **Speech-to-Image:** Turn spoken ideas into AI-generated images.
- **Instant Printing:** Print generated images directly using a Bluetooth
  thermal printer.
- **Accessible Controls:** Physical controls designed to provide an alternative
  to conventional touch-based interaction.
- **Portable Design:** Custom 3D-printed enclosure integrating the electronics
  and printer.
- **Creative Independence:** Enable users to create and print personalized
  images independently.

> **Project status:** Currently under development.

---

## Hardware & Bill of Materials

The following table lists the main components used in the current prototype.

### Electronics

| Purpose                    | Component                                                         |    Quantity |
| -------------------------- | ----------------------------------------------------------------- | ----------: |
| Compute                    | [Raspberry Pi 3 Model B+](https://amzn.eu/d/0fU28qcX)             |           1 |
| Printing                   | [PM290 Bluetooth Thermal Printer](https://amzn.eu/d/03OLWuhv)     |           1 |
| Display                    | [5-inch Touchscreen](https://share.temu.com/yGjV4foOnuB)          |           1 |
| Camera                     | [USB Webcam](https://amzn.eu/d/0f2nnZut)                          |           1 |
| Power Storage              | [18650 Li-ion Cells](https://share.temu.com/LAXsYsUSxNB)          |           3 |
| Battery Protection         | [3S 18650 BMS Module](https://share.temu.com/EnBzv5VpNqB)         |           1 |
| Battery Charging           | [Charging / Power Module](https://amzn.eu/d/0itjniGv)             |           1 |
| Battery Monitoring         | [Battery Capacity Display](https://amzn.eu/d/071G3Y4Z)            |           1 |
| Main Power                 | [On/Off Switch](https://amzn.eu/d/0a7THDR2)                       |           1 |
| Battery Display Activation | Momentary Push Button                                             |           1 |
| Voltage Regulation         | [DC-DC Step-Down Converter (5V / 3A)](https://amzn.eu/d/0dzyxEPF) |           1 |
| User Interface             | [Rotary Encoder Module](https://amzn.eu/d/0eSYXsM8)               |           1 |
| Connectivity               | USB and USB-C cables                                              | As required |

### Mechanical Components & 3D Printing

| Purpose        | Material / Component                                         |    Quantity |
| -------------- | ------------------------------------------------------------ | ----------: |
| Enclosure      | [GEEETECH White PETG, 1.75 mm](https://amzn.eu/d/01Hlx1xS)   | As required |
| Enclosure      | [GEEETECH Black PETG, 1.75 mm](https://amzn.eu/d/0ihQP6xG)   | As required |
| Enclosure      | [GEEETECH Beige PETG, 1.75 mm](https://amzn.eu/d/0aQmMUra)   | As required |
| Fasteners      | [Hex Socket Screws](https://amzn.eu/d/09cbuT9g)              | As required |
| Fasteners      | [Cylinder Head Screws](https://amzn.eu/d/0gcUv9en)           | As required |
| Thread Inserts | [Knurled Brass Threaded Inserts](https://amzn.eu/d/078HDTe6) | As required |

_Components and quantities may change during development._

---

## System Architecture

The system consists of several interconnected components:

| Component           | Responsibility                       |
| ------------------- | ------------------------------------ |
| Raspberry Pi 3 B+   | Main processing unit                 |
| USB Webcam          | Image capture                        |
| Touchscreen         | Visual feedback and interaction      |
| Rotary Encoder      | Physical user input                  |
| AI Image Generation | Generation of images from user input |
| PM290 Printer       | Physical output of generated images  |
| Battery System      | Portable power supply                |

### Intended Workflow

1. The user interacts with tomCam using its physical controls (Rotary Encoder,
   Touchscreen or Speech)
2. An image idea is provided through speech input.
3. The idea is processed and used to generate an image using an AI service.
4. The generated image is displayed for feedback.
5. The user can print the image directly using the integrated thermal printer.
6. The printed image can be used as a personalized sticker.

---

## Software & Technologies

| Technology              | Purpose                               |
| ----------------------- | ------------------------------------- |
| Python                  | Main application / system integration |
| Raspberry Pi OS         | Operating system                      |
| Bluetooth               | Printer communication                 |
| AI Image Generation API | Image generation                      |
| Speech Recognition      | Voice input                           |

_The final software architecture and technology stack are still evolving._

---

## Hands-Free Voice Control

The camera waits for the wake phrase **“Tom Cam”** using an offline Vosk
keyword model. After the wake phrase, it records the next spoken command and
sends that command to Google's online speech-recognition service. Ambient
audio is processed locally for the wake phrase and is not sent for
transcription. Internet access is required for command recognition and AI
image generation. Responses and prompts appear on the display; the camera
does not speak them aloud.

Install the Vosk package with the Python requirements, and download its small
English model once while online:

```bash
sudo apt install -y alsa-utils unzip
source .venv/bin/activate
pip install -r src/requirements.txt
mkdir -p data/models
cd data/models
wget https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
unzip vosk-model-small-en-us-0.15.zip
rm vosk-model-small-en-us-0.15.zip
cd ../..
```

The model is stored locally under `data/models/` and is not committed to Git.
The account running tomCam needs microphone access (usually the `audio` group)
and an ALSA recording device. Add the tomCam account to the audio group if
needed, then log out and back in:

```bash
sudo usermod -aG audio "$(id -un)"
```

The default microphone is `plughw:1,0`; set `TOMCAM_AUDIO_DEVICE` if it uses
another ALSA device.

For each command, say **“Tom Cam”**, wait for the display to say it is
listening, then say one command:

| Screen | Example commands |
| --- | --- |
| Home | “Open camera”, “create an image”, “open library”, “open settings” |
| Camera | “Take a picture”, “go home” |
| Voice to Image | “Create an image of a red bicycle”, “print image”, “new image” |
| Settings | “Open Wi-Fi”, “go home” |
| Wi-Fi | “Scan for networks”, “connect to [network name]”, “turn Wi-Fi off” |

When connecting to a protected network, say **“password is”** followed by the
password after the display asks for it. Password audio is sent to the online
speech-recognition service; the recognized password is not displayed. Say
**“cancel”** to abandon the connection. Wake phrases and commands are in
English. Touch controls remain available; the voice assistant pauses its
microphone capture while the voice-to-image page makes a manual recording.

---

## Raspberry Pi Wi-Fi Permissions

The in-app Wi-Fi settings use NetworkManager (`nmcli`) and default to the
`wlan0` interface. Check that NetworkManager is active with
`nmcli device status`. If using a USB Wi-Fi adapter with a different interface
name, set `TOMCAM_WIFI_INTERFACE` to the device name shown by that command
before starting tomCam (for example, `export TOMCAM_WIFI_INTERFACE=wlan1`).
If scanning reports a permission error, do not run the whole application as
root. Instead, grant Wi-Fi scanning/control and NetworkManager profile
management to a dedicated group. The rule permits managing NetworkManager
profiles (including system-wide saved networks), but does not grant general
sudo or root access:

```bash
getent group tomcam-network >/dev/null || sudo groupadd --system tomcam-network
sudo usermod -aG tomcam-network "$(id -un)"
sudo install -o root -g root -m 0644 \
  config/polkit/49-tomcam-network.rules \
  /etc/polkit-1/rules.d/49-tomcam-network.rules
sudo reboot
```

Run `usermod` for the account that actually runs tomCam (which may differ from
your SSH account). After reboot, verify permissions with
`nmcli general permissions`; scan, Wi-Fi toggle, network control and
connection profile changes should be allowed. New Wi-Fi profiles can
autoconnect at boot, and the touch keyboard supports letters, digits and
symbols for network passwords. This setup assumes Raspberry Pi OS is using
NetworkManager; it does not configure systems managed only by `dhcpcd`.

---

## Mechanical Design & Assembly

The camera enclosure and mechanical components are designed specifically for
tomCam and manufactured using a Prusa MK3S+.

CAD design and mechanical development are carried out using:

- **Fusion 360** – 3D modelling and mechanical design.
- **FDM 3D Printing** – Manufacturing of the enclosure and custom components.

<!-- Add CAD renders and assembly photos here -->

---

## Accessibility & Design Goals

Accessibility is a central consideration throughout the development of tomCam.

The project focuses on:

- Reducing dependence on fine motor skills.
- Providing physical alternatives to conventional touch interaction.
- Enabling creative expression through voice input.
- Making image creation and printing accessible through a single device.
- Supporting independent use wherever possible.

The interface and interaction model will be refined through practical testing
and feedback from potential users.

---

## Project Roadmap

- [x] Initial hardware concept
- [x] Custom enclosure design and 3D printing
- [x] Integration of main hardware components
- [x] Complete printer integration
- [ ] Implement and refine the user interface
- [x] Integrate speech recognition
- [x] Integrate AI image generation
- [x] Implement image preview and printing workflow
- [ ] Improve accessibility and usability
- [ ] Practical testing and user feedback

---

## Motivation

tomCam started with a simple idea:

**What if creating an image did not require drawing?**

For many people, drawing or interacting with conventional creative software can
be difficult or inaccessible. Yet the desire to create something personal remains.

By combining accessible physical interaction, AI-assisted image generation
and instant printing, tomCam explores a way to make creative expression more
accessible.
