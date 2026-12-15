# Per-image features

Read `computing.md` first. This file is written for frd-score 1.0.1. The functions are in the same part of the package as those in `computing-frd-value.md`.

The procedures in `computing-ood-and-pairs.md` need the features of every single image. They use FRD v1.

1. **Run `get_feature_extractor` one time.** Give it the version, v1, and the image dimension: 3 for volumes, 2 for other images. Keep what it gives back for step 2.
2. **Compute the features of each image** with `process_image_mask_pair`, on several images in parallel.
   - Its first argument is one pair: the image file and the mask file, or None when there is no mask.
   - Give it the result of step 1, and the same `resize_size` and version for every image.
   - It gives back None for an image it skips. For any other image it gives back three items: the list of feature values, the feature values by name, and the number of features.
3. **Keep names and features together.** Keep the files that gave features, in order, next to their features. Then remove the images with any NaN feature, and remove their names with them. These are the raw features, before any normalisation.
4. **Check** that there are as many names as lines of features, and that every image has the same number of features.
