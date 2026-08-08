
import cv2
import numpy as np
import os

PIXEL_SIZE_METERS = 10.0

VOLUME_COEFFICIENT_TONS_PER_KM2 = 22.0


def analyze_image(image_path, sensitivity=0.5, output_dir="sar_output", sample_id="sample"):
    os.makedirs(output_dir, exist_ok=True)

    img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise FileNotFoundError(f"Не удалось прочитать изображение: {image_path}")

    thresh_value = int(255 * (0.10 + sensitivity * 0.30))
    thresh_value = max(5, min(140, thresh_value))

    _, mask = cv2.threshold(img, thresh_value, 255, cv2.THRESH_BINARY_INV)

    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)

    dark_pixel_count = int(np.sum(mask > 0))
    total_pixels = int(img.shape[0] * img.shape[1])

    area_km2 = round((dark_pixel_count * (PIXEL_SIZE_METERS ** 2)) / 1_000_000, 2)
    volume_tons = round(area_km2 * VOLUME_COEFFICIENT_TONS_PER_KM2, 1)

    raw_out_path = os.path.join(output_dir, f"{sample_id}_raw.png")
    cv2.imwrite(raw_out_path, img)

    color_img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    overlay = color_img.copy()
    overlay[mask > 0] = [50, 0, 255]
    blended = cv2.addWeighted(overlay, 0.6, color_img, 0.4, 0)

    mask_out_path = os.path.join(output_dir, f"{sample_id}_mask.png")
    cv2.imwrite(mask_out_path, blended)

    return {
        "spill_area_sqkm": area_km2,
        "estimated_volume_tons": volume_tons,
        "detected_pixels": dark_pixel_count,
        "total_pixels": total_pixels,
        "threshold_used": thresh_value,
        "raw_image_filename": os.path.basename(raw_out_path),
        "mask_image_filename": os.path.basename(mask_out_path),
    }


if __name__ == "__main__":
    import glob
    test_images = glob.glob("raw/*.png") + glob.glob("raw/*.jpg") + glob.glob("raw/*.tif")
    if not test_images:
        print("Не найдено изображений в raw/. Положите туда .png/.jpg/.tif снимки.")
    for path in test_images:
        sample_id = os.path.splitext(os.path.basename(path))[0]
        result = analyze_image(path, sensitivity=0.5, sample_id=sample_id)
        print(f"{sample_id}: площадь={result['spill_area_sqkm']} км², "
              f"объём={result['estimated_volume_tons']} т, "
              f"тёмных пикселей={result['detected_pixels']}/{result['total_pixels']}")