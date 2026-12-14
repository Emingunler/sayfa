"""Üretilen görseli RGBA squircle maskesiyle assets/logo.png ve assets/app.ico dosyalarına dönüştürür."""
from pathlib import Path
import numpy as np
from PIL import Image

ICO_SIZES = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]


def make_squircle_mask_and_rim(size: int = 2048, margin_ratio: float = 0.035, power: float = 4.6):
    """4x süper örnekleme için süper-elips (squircle) alfa maskesi ve zarif iç cam kenar parıltısı üretir."""
    coords = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    yy, xx = np.meshgrid(coords, coords, indexing="ij")
    radius = 1.0 - margin_ratio
    dist = (np.abs(xx / radius) ** power + np.abs(yy / radius) ** power) ** (1.0 / power)

    # Anti-aliased kenar geçişi (~1.5 px)
    edge = 2.0 / size
    alpha = np.clip((1.0 + edge - dist) / (2.0 * edge), 0.0, 1.0)

    # Squircle sınırında ince şeffaf beyaz kenar vurgusu (Linear/Raycast stili cam çerçeve)
    rim_outer = 1.0
    rim_inner = 1.0 - (6.0 / size)
    rim = np.clip((dist - rim_inner) / max(1e-5, rim_outer - rim_inner), 0.0, 1.0) * alpha
    rim *= np.clip((1.0 + edge - dist) / (2.0 * edge), 0.0, 1.0)
    return (alpha * 255.0).astype(np.uint8), rim


def build_squircle_icon(source_path: Path, master_size: int = 2048) -> Image.Image:
    with Image.open(source_path) as src:
        rgba = src.convert("RGBA")
        w, h = rgba.size
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        rgba = rgba.crop((left, top, left + side, top + side))
        if rgba.size != (master_size, master_size):
            rgba = rgba.resize((master_size, master_size), Image.Resampling.LANCZOS)

    arr = np.array(rgba, dtype=np.float32)
    alpha_u8, rim = make_squircle_mask_and_rim(master_size)

    # Hafif iç cam kenar parıltısı harmanla
    rim_strength = 0.14 * rim[..., None]
    arr[:, :, :3] = np.clip(arr[:, :, :3] * (1.0 - rim_strength) + 255.0 * rim_strength, 0.0, 255.0)
    arr[:, :, 3] = alpha_u8.astype(np.float32)

    return Image.fromarray(arr.astype(np.uint8), mode="RGBA")


def main() -> None:
    assets_dir = Path(__file__).resolve().parent
    source_path = assets_dir / "icon_source.jpg"
    master = build_squircle_icon(source_path, master_size=2048)

    logo_512 = master.resize((512, 512), Image.Resampling.LANCZOS)
    logo_512.save(assets_dir / "logo.png", format="PNG")

    ico_layers = [master.resize(dim, Image.Resampling.LANCZOS) for dim in ICO_SIZES]
    ico_layers[0].save(
        assets_dir / "app.ico",
        format="ICO",
        sizes=ICO_SIZES,
        append_images=ico_layers[1:],
    )


if __name__ == "__main__":
    main()
