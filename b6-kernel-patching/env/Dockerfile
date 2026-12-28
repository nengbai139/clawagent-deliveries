# Environment image for B6 kernel security patching task.
# Build: docker build -t b6-kernel-patching -f env/Dockerfile .

FROM ubuntu:22.04

ARG DEBIAN_FRONTEND=noninteractive
ARG KERNEL_VERSION=6.6.30
ARG KERNEL_SRC=/usr/src/linux-6.6

# Ubuntu 22.04 官方源只带 clang-14；clang-16 从 LLVM 官方 apt 仓库安装。
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
    && curl -fsSL https://apt.llvm.org/llvm-snapshot.gpg.key -o /usr/share/keyrings/llvm.asc \
    && echo "deb [signed-by=/usr/share/keyrings/llvm.asc] https://apt.llvm.org/jammy/ llvm-toolchain-jammy-16 main" \
       > /etc/apt/sources.list.d/llvm16.list \
    && apt-get update && apt-get install -y --no-install-recommends \
        bc \
        bison \
        busybox-static \
        ca-certificates \
        clang-16 \
        cpio \
        curl \
        flex \
        gcc \
        kmod \
        libelf-dev \
        libssl-dev \
        lld-16 \
        llvm-16 \
        make \
        patch \
        python3 \
        python3-yaml \
        qemu-system-x86 \
        xz-utils \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/bin/clang-16 /usr/local/bin/clang \
    && ln -sf /usr/bin/ld.lld-16 /usr/local/bin/ld.lld \
    && clang --version | head -1

# Fetch and configure Linux 6.6 LTS source (build.sh enforces VERSION=6 PATCHLEVEL=6).
RUN mkdir -p /usr/src \
    && curl -fsSL "https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-${KERNEL_VERSION}.tar.xz" \
       -o /tmp/linux.tar.xz \
    && tar -xJf /tmp/linux.tar.xz -C /usr/src \
    && mv "/usr/src/linux-${KERNEL_VERSION}" "${KERNEL_SRC}" \
    && rm -f /tmp/linux.tar.xz \
    && make -C "${KERNEL_SRC}" defconfig \
    && sed -i 's/^CONFIG_MODULE_SIG=y/CONFIG_MODULE_SIG=n/' "${KERNEL_SRC}/.config" \
    && make -C "${KERNEL_SRC}" -j"$(nproc)" bzImage modules_prepare

ENV KERNEL_SRC=/usr/src/linux-6.6

WORKDIR /work
COPY . /work
