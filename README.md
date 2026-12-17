# TerraTrace

Minimal version-control tool for GeoTIFF satellite imagery.

## Install

```bash
pip install -e .
```

## CLI

```bash
terratrace init
terratrace add before.tif -m "baseline"
terratrace add after.tif -m "updated"
terratrace log
terratrace diff <commitA> <commitB> --threshold 0.2 --out out/
terratrace report <commitA> <commitB> --out report.html
```

## API

```bash
uvicorn terratrace.api:app --reload
```

Endpoints: `POST /commits`, `GET /commits`, `GET /diff/{a}/{b}`, `GET /report/{a}/{b}`.
