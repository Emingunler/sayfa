"""Sayfa (Konsept A) logo ve çok katmanlı uygulama ikonu üreticisi."""
from pathlib import Path
from PIL import Image, ImageDraw

ICO_SIZES = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]


def render_concept_a(size: int = 1024) -> Image.Image:
    """4x süper örnekleme (1024x1024) ile Konsept A logosunu çizer."""
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Koyu obsidyen (#14151A) yuvarlatılmış kare zemin ve ince şeffaf çerçeve
    draw.rounded_rectangle(
        (32, 32, 992, 992),
        radius=220,
        fill=(20, 21, 26, 255),
        outline=(255, 255, 255, 20),
        width=4,
    )

    # Arka sayfa katmanı (#2A3142) - hafif sol-yukarı ofsetli
    draw.rounded_rectangle(
        (232, 172, 672, 748),
        radius=48,
        fill=(42, 49, 66, 255),
    )

    # Ön sayfa katmanı gölgesi
    draw.rounded_rectangle(
        (316, 266, 756, 842),
        radius=48,
        fill=(8, 10, 16, 130),
    )

    # Ön sayfa katmanı (#F8FAFC) - hafif sağ-aşağı ofsetli
    draw.rounded_rectangle(
        (328, 252, 768, 828),
        radius=48,
        fill=(248, 250, 252, 255),
    )

    # Ön sayfanın sağ alt köşesinde elektrik mavisi (#3B82F6) keskin vektör kalem/imleç ucu
    # Küçük ikonlarda (16x16) bile seçilebilecek net, keskin ve yüksek kontrastlı geometri
    halo_poly = [
        (548, 578),
        (878, 694),
        (770, 770),
        (694, 878),
    ]
    draw.polygon(halo_poly, fill=(20, 21, 26, 245))

    nib_poly = [
        (586, 616),
        (848, 710),
        (752, 752),
        (710, 848),
    ]
    draw.polygon(nib_poly, fill=(59, 130, 246, 255))

    # Kalem ucu içindeki keskin açık vurgu (küçük nokta + yarık çizgisi)
    draw.line([(592, 622), (710, 740)], fill=(248, 250, 252, 240), width=10)
    draw.ellipse((694, 724, 734, 764), fill=(248, 250, 252, 255))

    return canvas


def main() -> None:
    assets_dir = Path(__file__).resolve().parent
    master = render_concept_a(1024)

    logo_512 = master.resize((512, 512), Image.Resampling.LANCZOS)
    logo_path = assets_dir / "logo.png"
    logo_512.save(logo_path, format="PNG")

    ico_layers = [master.resize(dim, Image.Resampling.LANCZOS) for dim in ICO_SIZES]
    ico_path = assets_dir / "app.ico"
    ico_layers[0].save(
        ico_path,
        format="ICO",
        sizes=ICO_SIZES,
        append_images=ico_layers[1:],
    )


if __name__ == "__main__":
    main()
