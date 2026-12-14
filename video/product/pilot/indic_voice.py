"""Local ONNX inference for the fixed Latin-script Indian English pilot copy."""

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort


class IndicVoice:
    def __init__(self, folder: Path) -> None:
        self.config = json.loads((folder / "config.json").read_text())
        self.sample_rate = self.config["sample_rate"]
        self.tokens = {symbol: index for index, symbol in enumerate(self.config["vocab"]["symbols"])}
        graph_dir = folder / "onnx"
        self.block_size = json.loads((graph_dir / "onnx_manifest.json").read_text())["frame_multiple"]
        options = ort.SessionOptions()
        options.intra_op_num_threads = 3
        self.encoder = self.session(graph_dir / "text_encoder.onnx", options)
        self.flow = self.session(graph_dir / "flow_decoder.onnx", options)
        self.vocoder = self.session(graph_dir / "vocoder.onnx", options)

    @staticmethod
    def session(graph: Path, options: ort.SessionOptions) -> ort.InferenceSession:
        return ort.InferenceSession(str(graph), options, providers=["CPUExecutionProvider"])

    def synthesize(self, text: str, speaker: str, speed: float, seed: int) -> np.ndarray:
        config = self.config
        profile = config["voices"][speaker]
        voice = config["ids"]["speakers"][profile]
        synthesis = config["synthesis"]
        tokens = np.zeros(2 * len(text) + 1, dtype=np.int64)
        tokens[1::2] = [self.tokens[f"c:{character}"] for character in text]
        mean, log_duration, condition = self.encoder.run(None, {
            "tokens": tokens[None, :],
            "token_lengths": np.array([tokens.size], dtype=np.int64),
            "language": np.array([config["ids"]["language"]], dtype=np.int64),
            "speaker": np.array([voice], dtype=np.int64),
            "style": np.array([config["ids"]["styles"][synthesis["style"]]], dtype=np.int64),
        })

        duration = np.ceil(np.exp(log_duration.ravel())) * synthesis["length_scale"][profile] / speed
        boundaries = np.cumsum(duration, dtype=np.float64)
        length = int(boundaries[-1])
        padded = ((length + self.block_size - 1) // self.block_size) * self.block_size
        indices = np.searchsorted(boundaries, np.arange(padded), side="right")
        mask = (np.arange(padded) < length).astype(np.float32)[None, None, :]
        expanded = np.take(mean, np.minimum(indices, mean.shape[-1] - 1), axis=-1) * mask

        rng = np.random.default_rng(seed)
        step_count = synthesis["n_timesteps"]
        latent = rng.standard_normal(expanded.shape, dtype=np.float32) * synthesis["temperature"]
        for step in range(step_count):
            velocity, = self.flow.run(None, {
                "x": latent,
                "mask": mask,
                "mu": expanded,
                "t": np.array([step / step_count], dtype=np.float32),
                "cond": condition,
            })
            latent += velocity / step_count

        center, spread = config["mel_stats"]
        real, imaginary = self.vocoder.run(None, {"mel": latent[:, :, :length] * spread + center})
        return self.waveform(real[0], imaginary[0])

    def waveform(self, real: np.ndarray, imaginary: np.ndarray) -> np.ndarray:
        settings = self.config["vocoder"]["head"]
        width = settings["n_fft"]
        hop = settings["hop_length"]
        window = np.hanning(width + 1)[:-1]
        frames = np.fft.irfft(real + 1j * imaginary, n=width, axis=0).T
        length = width + hop * (len(frames) - 1)
        signal = np.zeros(length)
        normalization = np.zeros(length)
        for index, frame in enumerate(frames):
            offset = index * hop
            signal[offset:offset + width] += frame * window
            normalization[offset:offset + width] += window**2
        interior = slice(width // 2, -width // 2)
        return (signal[interior] / normalization[interior]).astype(np.float32)
