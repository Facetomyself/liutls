use std::time::Duration;

use liutls::Session;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    println!("liutls native version: {}", liutls::version()?);
    println!("built-in presets: {:?}", liutls::list_presets()?);

    let session = Session::builder()
        .impersonate("safari_18_4_macos")
        .http_version("auto")
        .timeout(Duration::from_secs(15))
        .build()?;

    let resp = session
        .get("https://tls.peet.ws/api/all")
        .header("Accept-Language", "zh-CN,zh;q=0.9")
        .send()?
        .raise_for_status()?;

    println!(
        "status={} proto={} elapsed={:.1}ms tls={:?}",
        resp.status_code, resp.http_version, resp.elapsed_ms, resp.tls_info
    );

    let data: serde_json::Value = resp.json()?;
    println!("ja3_hash : {}", data["tls"]["ja3_hash"]);
    println!("ja4      : {}", data["tls"]["ja4"]);
    println!("akamai_h2: {}", data["http2"]["akamai_fingerprint"]);
    Ok(())
}
