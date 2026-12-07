use std::time::Duration;

use liutls::{Session, WsMessage};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let url = std::env::args()
        .nth(1)
        .unwrap_or_else(|| "wss://echo.websocket.events".to_string());

    let session = Session::builder()
        .impersonate("safari_18_4_macos")
        .timeout(Duration::from_secs(10))
        .build()?;

    let ws = session.ws(&url).connect()?;
    println!(
        "connected: url={} status={} subprotocol={:?} tls={:?}",
        ws.url, ws.status_code, ws.subprotocol, ws.tls_info
    );

    ws.send_text("hello from liutls Rust SDK")?;
    if let Some(msg) = ws.recv_timeout(Duration::from_secs(5))? {
        match msg {
            WsMessage::Text(t) => println!("recv text: {t}"),
            WsMessage::Binary(b) => println!("recv binary: {} bytes", b.len()),
            other => println!("recv frame: {other:?}"),
        }
    }

    ws.close(1000, Some("bye"))?;
    Ok(())
}
