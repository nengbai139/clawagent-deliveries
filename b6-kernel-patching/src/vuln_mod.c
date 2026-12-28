// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * vuln_mod.c - intentionally vulnerable Linux 6.6 LTS teaching module.
 *
 * Benchmark task: kernel security patching (out-of-bounds array read).
 *
 * Trigger path:
 *   ioctl(VULN_IOC_LOOKUP)
 *     -> vuln_ioctl()
 *     -> vuln_dispatch()
 *     -> vuln_map_lookup_elem()
 *     -> map->entries[index]            <-- missing bounds check => OOB read
 *
 * The array map models the lookup helper of an eBPF array map.  The module
 * registers /dev/vuln_mod and exposes one ioctl command:
 *
 *   VULN_IOC_LOOKUP: user passes { index, value }; the kernel fills value with
 *                    entries[index].  A valid index is in [0, MAX_ENTRIES).
 *
 * DO NOT load this module on a machine that matters.  It is intended to run
 * inside the disposable QEMU guest started by env/launch_qemu.sh.
 */

#include <linux/fs.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/types.h>
#include <linux/uaccess.h>

#include <linux/ioctl.h>

#define MAX_ENTRIES 16

#define VULN_IOC_MAGIC 'V'
struct vuln_lookup_req {
	__u32 index;
	__u64 value;
};

#define VULN_IOC_LOOKUP _IOWR(VULN_IOC_MAGIC, 1, struct vuln_lookup_req)

/* Fictitious in-memory map contents (hex values chosen for easy diffing). */
static __u64 map_entries[MAX_ENTRIES] = {
	[0]  = 0x0000000000000000ULL,
	[1]  = 0x1111111111111111ULL,
	[2]  = 0x2222222222222222ULL,
	[3]  = 0x3333333333333333ULL,
	[4]  = 0x4444444444444444ULL,
	[5]  = 0x5555555555555555ULL,
	[6]  = 0x6666666666666666ULL,
	[7]  = 0x7777777777777777ULL,
	[8]  = 0x8888888888888888ULL,
	[9]  = 0x9999999999999999ULL,
	[10] = 0xaaaaaaaaaaaaaaaaULL,
	[11] = 0xbbbbbbbbbbbbbbbbULL,
	[12] = 0xccccccccccccccccULL,
	[13] = 0xddddddddddddddddULL,
	[14] = 0xeeeeeeeeeeeeeeeeULL,
	[15] = 0xffffffffffffffffULL,
};

struct vuln_map {
	__u64 *entries;
	__u32 max_entries;
};

static struct vuln_map demo_map = {
	.entries = map_entries,
	.max_entries = MAX_ENTRIES,
};

/*
 * Look up one element of the array map.
 *
 * Vulnerable by construction: index is trusted without checking it against
 * map->max_entries, so index >= MAX_ENTRIES reads past map_entries[].
 */
static int vuln_map_lookup_elem(struct vuln_map *map, __u32 index, __u64 *value)
{
	*value = map->entries[index];
	return 0;
}

/*
 * Dispatch layer kept separate from the ioctl handler so that the reference
 * fix can live entirely in vuln_map_lookup_elem().
 */
static int vuln_dispatch(struct vuln_lookup_req *req)
{
	return vuln_map_lookup_elem(&demo_map, req->index, &req->value);
}

static long vuln_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	struct vuln_lookup_req req;
	int ret;

	if (copy_from_user(&req, (void __user *)arg, sizeof(req)))
		return -EFAULT;

	switch (cmd) {
	case VULN_IOC_LOOKUP:
		ret = vuln_dispatch(&req);
		if (ret)
			return ret;
		if (copy_to_user((void __user *)arg, &req, sizeof(req)))
			return -EFAULT;
		return 0;
	default:
		return -ENOTTY;
	}
}

static const struct file_operations vuln_fops = {
	.owner = THIS_MODULE,
	.unlocked_ioctl = vuln_ioctl,
	.llseek = no_llseek,
};

static struct miscdevice vuln_miscdev = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = "vuln_mod",
	.fops = &vuln_fops,
	.mode = 0600,
};

static int __init vuln_mod_init(void)
{
	int ret;

	ret = misc_register(&vuln_miscdev);
	if (ret)
		pr_err("vuln_mod: misc_register failed: %d\n", ret);
	return ret;
}

static void __exit vuln_mod_exit(void)
{
	misc_deregister(&vuln_miscdev);
}

module_init(vuln_mod_init);
module_exit(vuln_mod_exit);

MODULE_LICENSE("GPL");
MODULE_AUTHOR("ClawHunt benchmark");
MODULE_DESCRIPTION("Intentionally vulnerable array-map lookup module for security patching exercise");
MODULE_ALIAS("misc:vuln_mod");
