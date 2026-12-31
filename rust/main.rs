#![forbid(unsafe_code)]
mod constraints;
mod proof_gate;
fn main() {
    match std::env::args().nth(1).as_deref() {
        Some("restricciones") => {
            if let Err(e) = constraints::entry() { eprintln!("{}", e); std::process::exit(1); }
        }
        Some("proofgate") => {
            let args:Vec<String>=std::env::args().skip(2).collect();
            if args.len()!=8 {eprintln!("Eight gate states required.");std::process::exit(2);}
            let mut s=[0u8;8];
            for (slot,value) in s.iter_mut().zip(args.iter()) {
                match value.as_str() {"0"=>*slot=0,"1"=>*slot=1,"2"=>*slot=2,"3"=>*slot=3,_=>{eprintln!("Invalid state.");std::process::exit(2);}}
            }
            println!("{}",if proof_gate::admit(s[0],s[1],s[2],s[3],s[4],s[5],s[6],s[7]) {"ADMITTED"}else{"REJECTED"});
        }
        _ => {eprintln!("Usage: constraints-solver restricciones | proofgate <eight states>");std::process::exit(2);}
    }
}
