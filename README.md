# Young India public recruitment feed

[Job feed](https://roshanyadav1.github.io/young-india-feed/feed.json) · [Refresh status](https://github.com/Roshanyadav1/young-india-feed/actions/workflows/refresh.yml)

An independent index of selected Indian government recruitment notices. Always confirm deadlines, eligibility, syllabus and application instructions with the issuing authority. Machine readings are clues linked to pages of the original notice. They can contain errors. A notice display date may differ from the application deadline.

The workflow runs on a standard GitHub-hosted Linux runner at 00:19, 06:19, 12:19 and 18:19 UTC, or manually from the Actions tab. Scheduled runs may be delayed. The collector checks official sources, reads PDFs, runs local Tesseract OCR and validates the results. Pages receives only the final feed.json. The checkpoint job saves changed public listings for recovery. No user profiles, mobile app code, model files or downloaded PDFs are tracked here.

When a board fails, recent data may be retained and the source is marked unavailable. The workflow keeps the previous deployment if collection, validation or deployment fails. Review warnings in the Actions summary. GitHub may disable scheduled runs after 60 days of repository inactivity. Re-enable them from Actions if necessary.

OCR uses [Tesseract fast models](https://github.com/tesseract-ocr/tessdata_fast). Download hashes are in feed/models.sha256. To reproduce the checks on Linux with Python 3.13, Poppler and Tesseract installed, run the following in a virtual environment.

~~~sh
python -m pip install -r feed/requirements.txt
python feed/install_models.py
python -m unittest discover -s feed
python feed/collector.py
~~~
