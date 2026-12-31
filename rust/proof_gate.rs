// States: 0 missing, 1 verified, 2 failed; other values invalid.
pub fn admit(source: u8, contract: u8, tools: u8, positive: u8, negative: u8,
             tests: u8, interaction: u8, unchanged: u8) -> bool {
    source == 1 && contract == 1 && tools == 1 && positive == 1 &&
        negative == 1 && tests == 1 && interaction == 1 && unchanged == 1
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exhaust_states() {
        let mut allowed=0;
        for n in 0u32..65536 {
            let mut s=[0u8;8];
            for (i,x) in s.iter_mut().enumerate(){*x=((n>>(2*i))&3) as u8;}
            let result=admit(s[0],s[1],s[2],s[3],s[4],s[5],s[6],s[7]);
            assert_eq!(result,s.iter().filter(|&&x| x==1).count()==s.len());
            allowed+=usize::from(result);
        }
        assert_eq!(allowed,1);
    }
}
