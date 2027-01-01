// Package migrations 内嵌 SQL 迁移与种子数据脚本，
// 使二进制不依赖运行时工作目录中的 SQL 文件。
package migrations

import "embed"

//go:embed *.sql
var FS embed.FS
