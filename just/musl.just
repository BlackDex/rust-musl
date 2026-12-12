# Build the musl base layer, shared for all four architectures
[group('musl')]
[arg('platform_arch', pattern='amd64|arm64')]
ubuntu-base $platform_arch=host_arch:
    docker buildx build \
        --progress=plain \
        --platform="linux/${platform_arch}" \
        --target=base \
        --cache-from "type=registry,ref=${LOCAL_REGISTRY}/blackdex/rust-musl-buildcache:${platform_arch}-ubuntu-base" \
        --cache-to "type=registry,ref=${LOCAL_REGISTRY}/blackdex/rust-musl-buildcache:${platform_arch}-ubuntu-base,compression=zstd,compression-level=3,mode=max" \
        -f Dockerfile.musl-base \
        --load \
        .

[arg('platform_arch', pattern='amd64|arm64')]
[arg('tag', pattern='.+-musl|.+-musleabi|.+-musleabihf')]
[arg('tls_backend', pattern='openssl|aws-lc')]
_musl $tag $platform_arch $tls_backend $push: (ubuntu-base platform_arch)
    #!/usr/bin/env bash
    set -euo pipefail
    tls_suffix="-${tls_backend}"
    tls_suffix="${tls_suffix/#-openssl/}"
    docker buildx build \
        --progress=plain \
        --platform="linux/${platform_arch}" \
        --build-arg "TOOLCHAIN_REGISTRY=${TOOLCHAIN_REGISTRY}" \
        --build-arg "IMAGE_TAG=${tag}" \
        --build-arg "TLS_BACKEND=${tls_backend}" \
        --build-arg "RUST_CHANNEL=${BUILD_RUST_CHANNEL}" \
        -t "${LOCAL_REGISTRY}/blackdex/rust-musl:${tag}${tls_suffix}${TAG_POSTFIX}" \
        -t "${LOCAL_REGISTRY}/blackdex/rust-musl:${tag}${tls_suffix}${TAG_POSTFIX}${TAG_DATE}" \
        --cache-from "type=registry,ref=${LOCAL_REGISTRY}/blackdex/rust-musl-buildcache:${platform_arch}-ubuntu-base" \
        --cache-from "type=registry,ref=${LOCAL_REGISTRY}/blackdex/rust-musl-buildcache:${platform_arch}-${tag}${tls_suffix}" \
        --cache-to "type=registry,ref=${LOCAL_REGISTRY}/blackdex/rust-musl-buildcache:${platform_arch}-${tag}${tls_suffix},compression=zstd,compression-level=3,mode=max" \
        --output "type=image,oci-mediatypes=true,compression=zstd,compression-level=3,push=${push}" \
        -f Dockerfile.musl-base \
        --load \
        .

_musl_all $platform_arch $tls_backend $push: \
    (_musl "x86_64-musl" platform_arch tls_backend push) \
    (_musl "aarch64-musl" platform_arch tls_backend push) \
    (_musl "armv7-musleabihf" platform_arch tls_backend push) \
    (_musl "arm-musleabi" platform_arch tls_backend push)

# Build all four MUSL images.
[group('musl')]
musls $platform_arch=host_arch: (_musl_all platform_arch TLS_BACKEND PUSH)

# Build rust-musl container for x86_64/amd64
[group('musl')]
musl-x86_64 $platform_arch=host_arch: (_musl "x86_64-musl" platform_arch TLS_BACKEND PUSH)

# Build rust-musl container for aarch64/arm64
[group('musl')]
musl-aarch64 $platform_arch=host_arch: (_musl "aarch64-musl" platform_arch TLS_BACKEND PUSH)

# Build rust-musl container for armv7 (eabihf)
[group('musl')]
musl-armv7 $platform_arch=host_arch: (_musl "armv7-musleabihf" platform_arch TLS_BACKEND PUSH)

# Build rust-musl container for armv6 (eabi)
[group('musl')]
musl-arm $platform_arch=host_arch: (_musl "arm-musleabi" platform_arch TLS_BACKEND PUSH)

# Some aliasses
alias musl-amd64 := musl-x86_64
alias musl-arm64 := musl-aarch64
