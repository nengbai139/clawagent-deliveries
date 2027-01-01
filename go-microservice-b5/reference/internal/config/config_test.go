package config

import "testing"

func TestConfigDefaults(t *testing.T) {
	t.Setenv(EnvAddr, "")
	t.Setenv(EnvDBPath, "")
	t.Setenv(EnvBusyTimeoutMS, "")
	t.Setenv(EnvMaxOpenConns, "")

	cfg, err := FromEnv()
	if err != nil {
		t.Fatalf("FromEnv: %v", err)
	}
	if cfg.Addr != DefaultAddr || cfg.DBPath != DefaultDBPath ||
		cfg.BusyTimeoutMS != DefaultBusyTimeoutMS || cfg.MaxOpenConns != DefaultMaxOpenConns {
		t.Fatalf("unexpected defaults: %+v", cfg)
	}
}

func TestConfigFromEnvOverrides(t *testing.T) {
	t.Setenv(EnvAddr, "127.0.0.1:9090")
	t.Setenv(EnvDBPath, "/tmp/custom-orders.db")
	t.Setenv(EnvBusyTimeoutMS, "7500")
	t.Setenv(EnvMaxOpenConns, "4")

	cfg, err := FromEnv()
	if err != nil {
		t.Fatalf("FromEnv: %v", err)
	}
	if cfg.Addr != "127.0.0.1:9090" || cfg.DBPath != "/tmp/custom-orders.db" ||
		cfg.BusyTimeoutMS != 7500 || cfg.MaxOpenConns != 4 {
		t.Fatalf("unexpected override config: %+v", cfg)
	}
}

func TestConfigRejectsInvalidInts(t *testing.T) {
	t.Setenv(EnvBusyTimeoutMS, "0")
	if _, err := FromEnv(); err == nil {
		t.Fatal("expected error for ORDERS_BUSY_TIMEOUT_MS=0")
	}
}
