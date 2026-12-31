#![forbid(unsafe_code)]
mod constraints;
fn main() {
    if std::env::args().nth(1).as_deref() != Some("restricciones") { eprintln!("Usage: constraints-solver restricciones"); std::process::exit(2); }
    if let Err(e) = constraints::entry() { eprintln!("{}", e); std::process::exit(1); }
}
