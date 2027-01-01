// Package fixtures 把旧库的 schema 与种子 SQL 嵌进二进制，
// 让单体服务在空库上也能一键启动（go run ./cmd/server）。
package fixtures

import _ "embed"

//go:embed schema.sql
var SchemaSQL string

//go:embed seed.sql
var SeedSQL string
