#![warn(rust_2018_idioms)]
#![warn(rust_2021_compatibility)]
#![warn(rust_2024_compatibility)]
#![warn(unused)]
#![warn(nonstandard_style)]
#![warn(future_incompatible)]

use curl::easy::Easy;
use std::io::Write;
use std::process;

fn main() {
    let version = curl::Version::get();
    println!("version/features: \n{version:#?}");

    let url = "https://check-tls.akamai.io/v1/tlsinfo.json";

    let mut easy = Easy::new();
    easy.fail_on_error(true).unwrap();
    easy.url(url).unwrap();
    let mut body = Vec::new();
    {
        let mut transfer = easy.transfer();
        transfer
            .write_function(|chunk| Ok(body.write(chunk).unwrap_or(0)))
            .unwrap();
        transfer.perform().unwrap_or_else(|e| {
            println!("Failed: {e}");
            process::exit(1);
        });
    }

    let text = String::from_utf8_lossy(&body);
    for line in text.lines().filter(|line| !line.trim().is_empty()) {
        println!("{line}");
    }
}
