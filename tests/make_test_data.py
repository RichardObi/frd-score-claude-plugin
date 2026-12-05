"""Create small synthetic test datasets for the plugin's smoke tests.

Usage: python make_test_data.py <output_dir>
Needs numpy, Pillow and SimpleITK (all installed with frd-score).
"""

import os
import sys

import numpy as np
from PIL import Image, ImageFilter


def blobs(rng, n, size, contrast, noise):
    images, masks = [], []
    yy, xx = np.mgrid[0:size, 0:size]
    for _ in range(n):
        cy, cx = rng.integers(size // 4, 3 * size // 4, 2)
        r = rng.integers(size // 8, size // 4)
        mask = ((yy - cy) ** 2 + (xx - cx) ** 2) < r**2
        img = 90 + rng.normal(0, noise, (size, size))
        img[mask] += contrast
        images.append(np.clip(img, 0, 255).astype(np.uint8))
        masks.append((mask * 255).astype(np.uint8))
    return images, masks


def save_pngs(folder, arrays, prefix="img"):
    os.makedirs(folder, exist_ok=True)
    for i, a in enumerate(arrays):
        Image.fromarray(a).save(os.path.join(folder, f"{prefix}_{i:03d}.png"))


def main(out):
    rng = np.random.default_rng(0)
    real, real_masks = blobs(rng, 40, 64, contrast=60, noise=12)
    similar, similar_masks = blobs(rng, 40, 64, contrast=58, noise=13)
    shifted, shifted_masks = blobs(rng, 25, 64, contrast=20, noise=35)
    save_pngs(f"{out}/real", real)
    save_pngs(f"{out}/real_masks", real_masks)
    save_pngs(f"{out}/synthetic_good", similar)
    save_pngs(f"{out}/synthetic_good_masks", similar_masks)
    save_pngs(f"{out}/synthetic_bad", shifted)
    save_pngs(f"{out}/synthetic_bad_masks", shifted_masks)

    # Bad-set masks where one mask is empty (frd-score skips it silently)
    empty = [m.copy() for m in shifted_masks]
    empty[3][:] = 0
    save_pngs(f"{out}/synthetic_bad_masks_one_empty", empty)

    # Mask folder with a missing mask (count mismatch)
    save_pngs(f"{out}/real_masks_short", real_masks[:-1])

    # Blurred copies of the real images, same file names (paired comparison)
    os.makedirs(f"{out}/real_blurred", exist_ok=True)
    for i, a in enumerate(real):
        Image.fromarray(a).filter(ImageFilter.GaussianBlur(2)).save(f"{out}/real_blurred/img_{i:03d}.png")

    # Colour images
    save_pngs(f"{out}/colour", [np.stack([a, a // 2, 255 - a], -1) for a in real[:12]])

    # Non-ASCII folder name
    save_pngs(f"{out}/réel_ü", real[:15])

    # Nested folder (frd-score reads only the top level)
    save_pngs(f"{out}/nested/sub", real[:5])

    # A larger set for long-running job tests
    big, _ = blobs(np.random.default_rng(7), 300, 128, contrast=50, noise=15)
    save_pngs(f"{out}/big", big)

    import SimpleITK as sitk

    for name, contrast in [("vol_a", 60), ("vol_b", 25)]:
        os.makedirs(f"{out}/{name}", exist_ok=True)
        for i in range(8):
            vol = 90 + rng.normal(0, 10, (24, 32, 32))
            vol[8:16, 10:22, 10:22] += contrast
            img = sitk.GetImageFromArray(vol.astype(np.float32))
            sitk.WriteImage(img, f"{out}/{name}/case_{i:02d}.nii.gz")
    print("test data written to", out)


if __name__ == "__main__":
    main(sys.argv[1])
