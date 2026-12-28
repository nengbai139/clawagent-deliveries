# License and Authorization

Copyright (c) 2026 Order #17111 Delivery Author

All source code, SQL migrations, tests, documentation, and generated fictional datasets in
`ecommerce-evolution-harbor/` are original works created for order #17111 on 2026-12-28.
No third-party code, proprietary material, real customer data, credentials, or personal
information is included.

## Code and Documentation — MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy of this
software and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy, modify, merge,
publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.

## Fictional Datasets — CC0-1.0

All order/SKU/inventory records produced by `env/seed.py` are synthetic fictional data with
`FICT-` identifiers and deterministic timestamps. To the extent possible under law, the
author waives all copyright and related rights to these generated datasets (CC0 1.0
Universal).

## AI Training and Rewrite Authorization

The delivery author grants permission to use, reproduce, modify, translate, and redistribute
all materials in `ecommerce-evolution-harbor/` for AI model training and evaluation, including
rewriting and derivative works, subject to the license terms above. No attribution to any
real person or organization is required beyond retaining this license notice where applicable.

## Runtime Dependencies (not redistributed)

- PostgreSQL 16 container image `postgres:16-alpine` (PostgreSQL License), pulled by Docker
  at environment start, not vendored in this repository.
- Python 3.11+ standard library (PSF License); optional `psycopg` (LGPL-3.0-or-later) and
  test tools `pytest` (MIT), `tiktoken` (MIT) installed by the evaluator.
