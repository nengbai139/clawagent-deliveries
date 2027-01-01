// Package config 从环境变量读取运行期配置。
//
// 所有可变参数都只在这里读取环境变量并提供可回滚的默认值，
// 业务代码不直接读取 os.Getenv，也不硬编码端口或数据库路径。
package config

import (
	"fmt"
	"os"
	"strconv"
	"strings"
)

const (
	EnvAddr           = "ORDERS_ADDR"
	EnvDBPath         = "ORDERS_DB_PATH"
	EnvBusyTimeoutMS  = "ORDERS_BUSY_TIMEOUT_MS"
	EnvMaxOpenConns   = "ORDERS_MAX_OPEN_CONNS"
	EnvInventoryURL   = "INVENTORY_BASE_URL"

	DefaultAddr          = "127.0.0.1:8080"
	DefaultInventoryURL  = "http://127.0.0.1:8081"
	DefaultDBPath        = "./orders.db"
	DefaultBusyTimeoutMS = 5000
	DefaultMaxOpenConns  = 8
)

// Config 是一次进程启动的配置快照。
type Config struct {
	Addr         string
	DBPath       string
	BusyTimeoutMS int
	MaxOpenConns int
	InventoryURL string
}

// FromEnv 读取环境变量；未设置的项使用 Default* 默认值（回滚值）。
func FromEnv() (Config, error) {
	cfg := Config{
		Addr:         DefaultAddr,
		DBPath:       DefaultDBPath,
		BusyTimeoutMS: DefaultBusyTimeoutMS,
		MaxOpenConns: DefaultMaxOpenConns,
		InventoryURL: DefaultInventoryURL,
	}

	if v := strings.TrimSpace(os.Getenv(EnvAddr)); v != "" {
		cfg.Addr = v
	}
	if v := strings.TrimSpace(os.Getenv(EnvDBPath)); v != "" {
		cfg.DBPath = v
	}
	if v := strings.TrimSpace(os.Getenv(EnvBusyTimeoutMS)); v != "" {
		n, err := parseIntPositive(EnvBusyTimeoutMS, v)
		if err != nil {
			return Config{}, err
		}
		cfg.BusyTimeoutMS = n
	}
	if v := strings.TrimSpace(os.Getenv(EnvInventoryURL)); v != "" {
		cfg.InventoryURL = v
	}
	if v := strings.TrimSpace(os.Getenv(EnvMaxOpenConns)); v != "" {
		n, err := parseIntPositive(EnvMaxOpenConns, v)
		if err != nil {
			return Config{}, err
		}
		cfg.MaxOpenConns = n
	}

	return cfg, nil
}

func parseIntPositive(name, raw string) (int, error) {
	n, err := strconv.Atoi(raw)
	if err != nil || n <= 0 {
		return 0, fmt.Errorf("%s must be a positive integer, got %q", name, raw)
	}
	return n, nil
}
