# Dispute pilot

The review cut is 15 seconds, 1920×1080 at 30 fps. It opens on the ₹19,947 proposed labour deduction, follows the karigar’s objection and shows the application blocking the proposal. The shop absorbs the difference in the replacement terms and both sides approve. The film uses cropped recordings and stills from the synthetic jury walkthrough. The application records approval of terms without making a payment.

The three voice auditions read the same script using the local **Indic Tiny TTS Indian English** synthetic voices. Cinematic is the slower male read. Documentary, the selected voice for the pilot and both films, uses a measured female read. Conversational uses the male voice with a quicker opening and more emphasis on the karigar’s response. Spelling in the synthesis input guides pronunciation while captions retain the original script. Synthesis and video rendering ran locally without a paid API.

Voice source is Indic Tiny TTS by Sulabh Katiyar, whose Indian English voices were trained on the LIMMITS 2024 SYSPIN corpus by the Indian Institute of Science, Bangalore. The acoustic model is licensed CC BY 4.0 and its Vocos decoder is licensed MIT. [Model and license](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-english/blob/c2b1dd7607a2198483a7373a4d861e6663cc1c7c/LICENSE.md) · [SYSPIN Dataset Terms of Use](https://ee.iisc.ac.in/limmitsdataset/SYSPIN-Dataset-Terms.pdf)

## Reproduce or edit

1. Install the existing Remotion project dependencies and add `onnxruntime` and NumPy in an isolated Python environment.
2. Download `config.json` and the `onnx` directory from the [pinned Indian English model revision](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-english/tree/c2b1dd7607a2198483a7373a4d861e6663cc1c7c) into a directory outside the repository.
3. From `video/product`, set `PILOT_PYTHON` to that environment’s interpreter and run `pilot/render.sh /path/to/model-directory`. The script renders only `DisputePilot`.
4. To edit with audio and captions, open `npx remotion studio src/index.ts --props=out/pilot/props.json` and select `DisputePilot`.

The pilot MP4, WAV auditions, and SRT/VTT captions are under `out/pilot`. The score, sound cues, and working dialogue are separate WAV stems under `public/audio/pilot`. Caption timings use the generated line audio boundaries and are applied on the video frame grid. The pilot uses the existing Fraunces and Hanken Grotesk assets. Score and sound cues are original synthesized audio.

Open [the listening room](review.html) locally after rendering. Each 15-second take uses the same words. The music drops at the objection, the latch sounds when the block appears and a two-note cue signals the replacement approval. All files are local. No cloud voice service is involved.

### Production choices

- [Video Shotcraft](https://github.com/Vincentwei1021/video-shotcraft) informed the voice-led cuts and headline reveals. [Remotion skills](https://github.com/remotion-dev/skills) fit the project's existing React composition and frame timing. The two-member team fits the [free license](https://www.remotion.dev/license).
- The shot review uses sampled frames and the edit timeline, drawing on [rea-video](https://github.com/JuneYaooo/rea-video). The production uses original procedural audio in Python and focused crops of Playwright captures. [Earshot](https://github.com/Leonxlnx/earshot) and [OpenScreen](https://github.com/getopenscreen/openscreen) were design references only.
- A local CPU voice and a composed score left the GPU available for rendering. [Indic Parler](https://huggingface.co/ai4bharat/indic-parler-tts) lists the regional languages needed for a future audition. [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) does not list Hindi, Kannada or Telugu. No regional pilot was rendered.
