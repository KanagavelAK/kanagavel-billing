# vendor/

Python packages for building the app without internet (Linux versions, checked against the
hashes in `backend/uv.lock`). Filled by `update.bat`/`start.bat` when online, or by hand:

    cd backend
    uv run --with pip python scripts/vendor_wheels.py

Not committed to Git. If this folder is empty or out of date, the Docker build downloads
the packages from PyPI instead.
