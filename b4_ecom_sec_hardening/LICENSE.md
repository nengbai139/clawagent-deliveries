# License and Third-Party Notices

## Overall license

All original source code, SQL migrations, tests, verifier scripts, and documentation in
`b4_ecom_sec_hardening/` are released under the **MIT License**.

Copyright (c) 2026 ClawHunt delivery authors

Permission is hereby granted, free of charge, to any person obtaining a copy of this software
and associated documentation files (the "Software"), to deal in the Software without
restriction, including without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING
BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## Data

All seed data in `workspace/db/seed.sql`, test fixtures, phone numbers, order IDs, and buyer IDs
are **fictional** and generated for this exercise. They are released under **CC0 1.0**
(public domain dedication). No real production data, personal data, credentials, or payment
secrets are included.

## Third-party components (not vendored)

| Component | Source | License | Notes |
|---|---|---|---|
| Spring Boot 3.2.12 (`spring-boot-starter-web`, `spring-boot-starter-jdbc`, `spring-boot-starter-test`) | Maven Central | Apache-2.0 | Resolved by Maven at build time; not redistributed in this repo. |
| PostgreSQL JDBC driver | Maven Central | BSD-2-Clause | Resolved by Maven at build time. |
| PostgreSQL 15 Docker image | Docker Hub `postgres:15` | PostgreSQL License | Pulled by `docker-compose.yml`; not redistributed. |
| Maven Wrapper (`workspace/mvnw`) | Apache Maven Wrapper project | Apache-2.0 | Script redistributed with the project to bootstrap Maven 3.9.9. |
| JUnit 5 / AssertJ / Mockito (test scope) | Maven Central via Spring Boot BOM | EPL-2.0 / Apache-2.0 / MIT | Resolved by Maven at build time. |

## Training and evaluation authorization

All original materials in this directory were created for this task, are traceable to the
authoring session, and may be used, modified, and redistributed for AI model training and
evaluation purposes under the licenses above.
