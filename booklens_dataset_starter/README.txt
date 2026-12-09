BOOKLENS – COVER WORKFLOW DATASET STARTER

WHAT IS INCLUDED
- metadata_template.csv: one row per original cover image.
- crop_boundaries_template.csv: optional four-corner annotations for perspective/crop evaluation.
- docs/allowed_values.csv: branch and subject values transcribed from the supplied UI screenshots.
- images/original/: put original camera/upload images here.
- images/cropped/: optional manually verified cover crops go here.

HOW TO FILL metadata_template.csv
Required columns:
filename,title,author,subject,branch

Example format (illustrative only; replace with verified information):
cover001.jpg,Introduction to Algorithms,Thomas H. Cormen,Data Structures and Algorithms,Computer Science and Engineering

Use the exact filename, including extension. Leave author blank if it cannot be verified.
Choose subject and branch values from docs/allowed_values.csv. Do not guess labels.

HOW TO FILL crop_boundaries_template.csv
Only needed if you want to evaluate the cropper's boundary detection.
Coordinates are pixel positions in the ORIGINAL image:
- origin (0,0) is the top-left corner
- x increases to the right; y increases downward
- enter the four cover corners in this order:
  top-left, top-right, bottom-right, bottom-left
- image_width and image_height are the original image dimensions
If you do not have these coordinates, leave this file with only its header and provide verified cropped images instead.

RECOMMENDED FIRST TEST SET
Start with 20–30 varied cover photos, if available:
- straight-on and angled photos
- bright and dim lighting
- different cover colors and layouts
- books with text near the edges
Keep the labels manually verified.

IMPORTANT
The screenshots supplied so far show the subject and branch dropdown choices, not actual book-cover examples.
This starter pack contains templates only; it does not contain book images or verified book labels.
