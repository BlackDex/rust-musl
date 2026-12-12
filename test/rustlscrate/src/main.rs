#![warn(rust_2018_idioms)]
#![warn(rust_2021_compatibility)]
#![warn(rust_2024_compatibility)]

use http_body_util::{BodyExt, Empty};
use hyper::body::Bytes;
use hyper_rustls::ConfigBuilderExt;
use hyper_util::{client::legacy::Client, rt::TokioExecutor};

fn main() {
    // Send GET request and inspect result, with proper error handling.
    if let Err(e) = run_client() {
        eprintln!("FAILED: {e}");
        std::process::exit(1);
    }
}

fn error(err: String) -> std::io::Error {
    std::io::Error::other(err)
}

#[tokio::main]
async fn run_client() -> std::io::Result<()> {
    // Prepare the TLS client config
    let tls = rustls::ClientConfig::builder_with_protocol_versions(&[&rustls::version::TLS13])
        .with_webpki_roots()
        .with_no_client_auth();

    // Prepare the HTTPS connector
    let https = hyper_rustls::HttpsConnectorBuilder::new()
        .with_tls_config(tls)
        .https_or_http()
        .enable_http1()
        .build();

    // Build the hyper client from the HTTPS connector.
    let client: Client<_, Empty<Bytes>> = Client::builder(TokioExecutor::new()).build(https);

    // Prepare a chain of futures which sends a GET request, inspects
    // the returned headers, collects the whole body and prints it to
    // stdout.
    let fut = async move {
        let res = client
            .get("https://check-tls.akamai.io/v1/tlsinfo.json".parse().unwrap())
            .await
            .map_err(|e| error(format!("Could not get: {:?}", e)))?;

        if !res.status().is_success() {
            return Err(error(format!("TLS check returned {}", res.status())));
        }

        println!("Status: {}", res.status());
        println!("Headers: {:#?}", res.headers());

        let body = res
            .into_body()
            .collect()
            .await
            .map_err(|e| error(format!("Could not get body: {:?}", e)))?
            .to_bytes();

        println!("Body:");
        for line in String::from_utf8_lossy(&body).lines() {
            if !line.trim().is_empty() {
                println!("{line}");
            }
        }

        Ok(())
    };

    fut.await
}
