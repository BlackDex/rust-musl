#![warn(rust_2018_idioms)]
#![warn(rust_2021_compatibility)]
#![warn(rust_2024_compatibility)]

use bytes::Bytes;
use http_body_util::BodyExt;

use http_body_util::Empty;
use hyper_tls::HttpsConnector;
use hyper_util::{client::legacy::Client, rt::TokioExecutor};

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let https = HttpsConnector::new();

    let client = Client::builder(TokioExecutor::new()).build::<_, Empty<Bytes>>(https);

    let res = client
        .get("https://check-tls.akamai.io/v1/tlsinfo.json".parse()?)
        .await?;

    println!("Status: {}", res.status());
    println!("Headers:\n{:#?}", res.headers());

    let body = res.into_body().collect().await?.to_bytes();

    print!("Body: ");
    for line in String::from_utf8_lossy(&body).lines() {
        if !line.trim().is_empty() {
            println!("{line}");
        }
    }

    Ok(())
}
