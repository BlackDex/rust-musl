#![warn(rust_2018_idioms)]
#![warn(rust_2021_compatibility)]
#![warn(rust_2024_compatibility)]

use openssl::{
    hash::{MessageDigest, hash},
    version::{platform, version},
};

fn main() {
    let data: &[u8] = b"Hello, Crypto world";
    let digest = hash(MessageDigest::sha256(), data);

    println!("version: {}", version());
    println!("{}", platform());
    println!("{}", std::str::from_utf8(data).ok().unwrap());
    println!("hash:  {:x?}", digest);
    println!(
        "hash-chk: [a3, c1, b8, 89, 7a, 94, 4d, 8, b7, e9, f2, c2, 3b, 6d, 6b, 71, ad, 4, f6, 2, ec, 8a, 7a, 3f, f7, a, bc, be, 84, 8d, 83, d]"
    );
}
