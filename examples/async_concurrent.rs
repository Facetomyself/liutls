//! Concurrent asynchronous requests on one Safari session (works with any async runtime;
//! this example drives the futures with a tiny built-in executor, no runtime needed).
//!
//! With tokio:
//!     let resp = session.get(url).header_mode("cors").send_async().await?;
//!     let handles: Vec<_> = urls.iter()
//!         .map(|u| tokio::spawn(session.get(u.clone()).send_async()))
//!         .collect();
//!
//! Run: cargo run --example async_concurrent -- https://example.com/ https://example.org/

use std::future::Future;
use std::pin::Pin;
use std::sync::Arc;
use std::task::{Context, Poll, Wake, Waker};

fn main() -> liutls::Result<()> {
    let urls: Vec<String> = std::env::args().skip(1).collect();
    let urls = if urls.is_empty() {
        vec!["https://tls.peet.ws/api/all".to_string()]
    } else {
        urls
    };
    let session = liutls::Session::builder()
        .impersonate("safari_26_macos")
        .build()?;

    let futures: Vec<_> = urls
        .iter()
        .map(|u| session.get(u.clone()).header_mode("navigate").send_async())
        .collect();
    for (url, resp) in urls.iter().zip(join_all(futures)) {
        let resp = resp?;
        println!(
            "{url}: {} {} connection={:?} stream={:?} wire={}B decoded={}B",
            resp.status_code,
            resp.http_version,
            resp.connection_id,
            resp.stream_id,
            resp.encoded_body_size,
            resp.decoded_body_size,
        );
    }
    Ok(())
}

/// Polls all futures to completion on the current thread (parks while none is ready).
fn join_all<F: Future + Unpin>(mut futs: Vec<F>) -> Vec<F::Output> {
    struct Unpark(std::thread::Thread);
    impl Wake for Unpark {
        fn wake(self: Arc<Self>) {
            self.0.unpark();
        }
    }
    let waker = Waker::from(Arc::new(Unpark(std::thread::current())));
    let mut cx = Context::from_waker(&waker);
    let mut out: Vec<Option<F::Output>> = futs.iter().map(|_| None).collect();
    while out.iter().any(Option::is_none) {
        for (slot, fut) in out.iter_mut().zip(futs.iter_mut()) {
            if slot.is_none() {
                if let Poll::Ready(v) = Pin::new(fut).poll(&mut cx) {
                    *slot = Some(v);
                }
            }
        }
        if out.iter().any(Option::is_none) {
            std::thread::park();
        }
    }
    out.into_iter().map(Option::unwrap).collect()
}
