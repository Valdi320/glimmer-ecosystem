use std::io::{self, Read};
use std::time::{Duration,Instant};
const MAX_NODES:usize=300_000;
#[derive(Clone,Debug)]
enum E{N(i128),V(usize),Unary(&'static str,Box<E>),Binary(&'static str,Box<E>,Box<E>)}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
enum T{F,U,Y}
#[derive(Clone,Copy,Debug)]
enum Val{I(i128,i128),B(T)}
fn neg(a:T)->T{match a{T::F=>T::Y,T::Y=>T::F,T::U=>T::U}}
fn and(a:T,b:T)->T{if a==T::F||b==T::F{T::F}else if a==T::Y&&b==T::Y{T::Y}else{T::U}}
fn or(a:T,b:T)->T{neg(and(neg(a),neg(b)))}
fn ty(e:&E)->Result<bool,String>{match e {
 E::N(_)|E::V(_)=>Ok(false),
 E::Unary(op,a)=>{let b=ty(a)?;if (*op=="not")==b{Ok(b)}else{Err("tipo de operador unario".into())}},
 E::Binary(op,a,b)=>{let x=ty(a)?;let y=ty(b)?;match *op{
  "add"|"sub"|"mul" if !x&&!y=>Ok(false),
  "lt"|"le"|"gt"|"ge" if !x&&!y=>Ok(true),
  "eq"|"ne" if x==y=>Ok(true),
  "and"|"or"|"implies" if x&&y=>Ok(true),
  _=>Err("tipos incompatibles".into())}}
}}
fn depth(e:&E)->usize{match e{E::N(_)|E::V(_)=>1,E::Unary(_,a)=>1+depth(a),E::Binary(_,a,b)=>1+depth(a).max(depth(b))}}
fn parse(line:&str,n:usize)->Result<E,String>{
 let mut st:Vec<E>=Vec::new();let mut count=0;
 for v in line.split_ascii_whitespace(){
  count+=1;if count>160{return Err("expresión demasiado larga".into())}
  if let Some(i)=v.strip_prefix('v').and_then(|x|x.parse::<usize>().ok()){if i>=n{return Err("variable fuera de rango".into())}st.push(E::V(i));continue}
  if let Some(i)=v.strip_prefix('i').and_then(|x|x.parse::<i128>().ok()){if !(-1_000_000..=1_000_000).contains(&i){return Err("constante fuera de rango".into())}st.push(E::N(i));continue}
  let op=match v{"add"=>"add","sub"=>"sub","mul"=>"mul","eq"=>"eq","ne"=>"ne","lt"=>"lt","le"=>"le","gt"=>"gt","ge"=>"ge","and"=>"and","or"=>"or","not"=>"not","implies"=>"implies","neg"=>"neg",_=>return Err("operador inválido".into())};
  let b=st.pop().ok_or("pila de expresión incompleta")?;
  if op=="not"||op=="neg"{st.push(E::Unary(op,Box::new(b)))}else{let a=st.pop().ok_or("pila de expresión incompleta")?;st.push(E::Binary(op,Box::new(a),Box::new(b)))}
 }
 if st.len()!=1{return Err("expresión incompleta".into())}
 let e=st.pop().unwrap();if !ty(&e)?||depth(&e)>32{return Err("restricción no booleana o demasiado profunda".into())}Ok(e)
}
fn eq(a:(i128,i128),b:(i128,i128))->T{if a.1<b.0||b.1<a.0{T::F}else if a.0==a.1&&a==b{T::Y}else{T::U}}
fn le(a:(i128,i128),b:(i128,i128))->T{if a.1<=b.0{T::Y}else if a.0>b.1{T::F}else{T::U}}
fn lt(a:(i128,i128),b:(i128,i128))->T{if a.1<b.0{T::Y}else if a.0>=b.1{T::F}else{T::U}}
fn eval(e:&E,domains:&[(i128,i128)],values:&[Option<i128>])->Result<Val,String>{
 let v=match e{
  E::N(x)=>Val::I(*x,*x),
  E::V(i)=>match values[*i]{Some(x)=>Val::I(x,x),None=>Val::I(domains[*i].0,domains[*i].1)},
  E::Unary(op,a)=>match (*op,eval(a,domains,values)?){("not",Val::B(a))=>Val::B(neg(a)),("neg",Val::I(a,b))=>Val::I(b.checked_neg().ok_or("desbordamiento")?,a.checked_neg().ok_or("desbordamiento")?),_=>return Err("tipo unario".into())},
  E::Binary(op,a,b)=>{let va=eval(a,domains,values)?;let vb=eval(b,domains,values)?;
   match (va,vb){
    (Val::I(a,b),Val::I(c,d))=>match *op{
      "add"=>Val::I(a.checked_add(c).ok_or("desbordamiento")?,b.checked_add(d).ok_or("desbordamiento")?),
      "sub"=>Val::I(a.checked_sub(d).ok_or("desbordamiento")?,b.checked_sub(c).ok_or("desbordamiento")?),
      "mul"=>{let v=[a.checked_mul(c).ok_or("desbordamiento")?,a.checked_mul(d).ok_or("desbordamiento")?,b.checked_mul(c).ok_or("desbordamiento")?,b.checked_mul(d).ok_or("desbordamiento")?];Val::I(*v.iter().min().unwrap(),*v.iter().max().unwrap())},
      "eq"=>Val::B(eq((a,b),(c,d))),"ne"=>Val::B(neg(eq((a,b),(c,d)))),
      "le"=>Val::B(le((a,b),(c,d))),"lt"=>Val::B(lt((a,b),(c,d))),
      "ge"=>Val::B(le((c,d),(a,b))),"gt"=>Val::B(lt((c,d),(a,b))),_=>return Err("tipo numérico".into())},
    (Val::B(a),Val::B(b))=>match *op{
      "and"=>Val::B(and(a,b)),"or"=>Val::B(or(a,b)),"implies"=>Val::B(or(neg(a),b)),
      "eq"|"ne"=>{let t=if a==T::U||b==T::U{T::U}else if a==b{T::Y}else{T::F};Val::B(if *op=="ne"{neg(t)}else{t})},
      _=>return Err("tipo booleano".into())},_=>return Err("tipo mixto".into())
   }
  }
 };Ok(v)
}
#[derive(Debug)]
struct Sol{first:Option<Vec<i128>>,alt:Option<Vec<i128>>,complete:bool,nodes:usize}
struct Search<'a>{ds:&'a[(i128,i128)],cs:&'a[E],targets:&'a[usize],order:Vec<usize>,values:Vec<Option<i128>>,sol:Sol,deadline:Instant}
impl Search<'_>{fn visit(&mut self,level:usize)->Result<(),String>{
 if self.sol.alt.is_some()||!self.sol.complete{return Ok(())}
 self.sol.nodes+=1;if self.sol.nodes>MAX_NODES||Instant::now()>self.deadline{self.sol.complete=false;return Ok(())}
 if let Some(ref first)=self.sol.first {
  if self.targets.iter().all(|i|self.values[*i]==Some(first[*i])){return Ok(())}
 }
 let mut all=true;
 for c in self.cs{match eval(c,self.ds,&self.values)?{Val::B(T::F)=>return Ok(()),Val::B(T::Y)=>(),Val::B(T::U)=>all=false,_=>return Err("restricción no booleana".into())}}
 // When every interval expression is definitely true, all extensions are valid.
 // Construct witnesses directly; check alternate target values without multiplying hidden variables.
 if all {
  let x:Vec<i128>=self.values.iter().enumerate().map(|(i,v)|v.unwrap_or(self.ds[i].0)).collect();
  if let Some(ref a)=self.sol.first {
   if self.targets.iter().any(|i|a[*i]!=x[*i]){self.sol.alt=Some(x);return Ok(())}
  }else{self.sol.first=Some(x.clone())}
  for i in self.targets {
   if self.values[*i].is_none() && self.ds[*i].0!=self.ds[*i].1{
    let mut y=x.clone();y[*i]=self.ds[*i].1;
    if self.sol.first.as_ref().is_some_and(|a|self.targets.iter().any(|j|a[*j]!=y[*j])){self.sol.alt=Some(y);return Ok(())}
   }
  }
  return Ok(())
 }
 if level==self.order.len(){
  if !all{return Err("testigo no verificado".into())}
  let x:Vec<i128>=self.values.iter().map(|x|x.unwrap()).collect();
  if let Some(ref a)=self.sol.first{if self.targets.iter().any(|i|a[*i]!=x[*i]){self.sol.alt=Some(x)}}else{self.sol.first=Some(x)}
  return Ok(())
 }
 let i=self.order[level];let (a,b)=self.ds[i];
 for x in a..=b{self.values[i]=Some(x);self.visit(level+1)?;if self.sol.alt.is_some()||!self.sol.complete{break}}
 self.values[i]=None;Ok(())
}}
fn solve(ds:&[(i128,i128)],cs:&[E],targets:&[usize])->Result<Sol,String>{
 let mut order:Vec<usize>=(0..ds.len()).collect();
 // Prefer smaller domains and target variables, while still exactly enumerate if necessary.
 order.sort_by_key(|i|(ds[*i].1-ds[*i].0,!targets.contains(i),*i));
 let mut s=Search{ds,cs,targets,order,values:vec![None;ds.len()],sol:Sol{first:None,alt:None,complete:true,nodes:0},deadline:Instant::now()+Duration::from_secs(3)};
 s.visit(0)?;if s.sol.alt.is_some(){s.sol.complete=false}Ok(s.sol)
}
fn input(s:&str)->Result<Sol,String>{
 let mut l=s.lines();let n=l.next().ok_or("falta número de variables")?.parse::<usize>().map_err(|_|"número inválido")?;
 if !(1..=24).contains(&n){return Err("1–24 variables".into())}
 let mut ds=Vec::new();
 for _ in 0..n{let a:Vec<&str>=l.next().ok_or("falta dominio")?.split_ascii_whitespace().collect();if a.len()!=2{return Err("dominio inválido".into())}let lo=a[0].parse::<i128>().map_err(|_|"dominio inválido")?;let hi=a[1].parse::<i128>().map_err(|_|"dominio inválido")?;
 if lo>hi||lo< -1_000_000||hi>1_000_000||hi-lo>1000{return Err("dominio fuera de límites".into())}ds.push((lo,hi));}
 let nt=l.next().ok_or("faltan objetivos")?.split_ascii_whitespace().map(|x|x.parse::<usize>().map_err(|_|"objetivo inválido")).collect::<Result<Vec<_>,_>>()?;
 if nt.is_empty()||nt.len()>16||nt.iter().any(|i|*i>=n){return Err("objetivos inválidos".into())}
 let m=l.next().ok_or("falta número de restricciones")?.parse::<usize>().map_err(|_|"número inválido")?;
 if !(1..=64).contains(&m){return Err("1–64 restricciones".into())}
 let mut cs=Vec::new();for _ in 0..m{cs.push(parse(l.next().ok_or("falta restricción")?,n)?)}
 if l.any(|x|!x.trim().is_empty()){return Err("datos adicionales".into())}
 solve(&ds,&cs,&nt)
}
pub fn entry()->Result<(),String>{
 let mut s=String::new();io::stdin().take(65537).read_to_string(&mut s).map_err(|e|e.to_string())?;
 if s.len()>65536{return Err("modelo demasiado grande".into())}
 let sol=input(&s)?;
 let vecjson=|x:Option<Vec<i128>>|match x{Some(v)=>format!("[{}]",v.iter().map(|x|x.to_string()).collect::<Vec<_>>().join(",")),None=>"null".into()};
 let status=if sol.first.is_some(){"sat"}else if sol.complete{"unsat"}else{"unknown"};
 let unique=if sol.first.is_none(){"null"}else if sol.alt.is_some(){"false"}else if sol.complete{"true"}else{"null"};
 println!("{{\"status\":\"{}\",\"witness\":{},\"alternative\":{},\"unique_target\":{},\"complete\":{},\"nodes\":{}}}",status,vecjson(sol.first),vecjson(sol.alt),unique,sol.complete,sol.nodes);Ok(())
}
#[cfg(test)]mod tests{
 use super::*;
 #[test]fn unique(){let s=input("2\n0 10\n0 10\n0\n2\nv0 v1 add i10 eq\nv1 i4 eq\n").unwrap();assert_eq!(s.first,Some(vec![6,4]));assert!(s.complete);}
 #[test]fn alternate(){let s=input("2\n0 3\n0 3\n0\n1\nv0 v1 add i3 eq\n").unwrap();assert!(s.alt.is_some());}
 #[test]fn target_unique_even_hidden(){let s=input("2\n0 3\n0 3\n0\n1\nv0 i2 eq\n").unwrap();assert!(s.alt.is_none()&&s.complete);}
 #[test]fn unsat(){let s=input("1\n0 3\n0\n2\nv0 i1 eq\nv0 i2 eq\n").unwrap();assert!(s.first.is_none()&&s.complete);}
 #[test]fn invalid(){for a in ["v2 i0 eq","v0 i1 add","v0 not","v0 i1 eq i1 and","v0 ; eq","v0 i1 eq i2","v0 i99999999 eq"]{assert!(parse(a,1).is_err(),"{a}");}}
 #[test]fn signed_mul(){let s=input("2\n-5 5\n-4 4\n0 1\n1\nv0 v1 mul i-6 eq\n").unwrap();let x=s.first.unwrap();assert_eq!(x[0]*x[1],-6);}
 #[test]fn bounds(){assert!(input("1\n0 1001\n0\n1\nv0 i1 eq").is_err());}
 #[test]fn interval_soundness(){
 let mut tested=0;
 for a in -3..=3i128{for b in a..=3{for c in -3..=3i128{for d in c..=3{
  for op in ["eq","ne","lt","le","gt","ge"]{
   for expr in [format!("v0 v1 {op}"),format!("v0 v1 mul i2 {op}"),format!("v0 v1 sub i1 {op}")].iter(){
    let e=parse(expr,2).unwrap();let iv=eval(&e,&[(a,b),(c,d)],&[None,None]).unwrap();
    let mut outcomes=Vec::new();for x in a..=b{for y in c..=d{match eval(&e,&[(a,b),(c,d)],&[Some(x),Some(y)]).unwrap(){Val::B(T::Y)=>outcomes.push(true),Val::B(T::F)=>outcomes.push(false),_=>panic!("punto no exacto")}}}
    match iv{Val::B(T::Y)=>assert!(outcomes.iter().all(|v|*v)),Val::B(T::F)=>assert!(outcomes.iter().all(|v|!*v)),Val::B(T::U)=>(),_=>panic!("tipo")}
    tested+=1;
   }
  }
 }}}}
 assert_eq!(tested,14112);println!("INTERVALOS_CONTRASTADOS {tested}");
 }
 #[test]fn unconstrained_hidden_dimensions(){let ds=vec![(0,1000);24];let e=parse("v0 i42 eq",24).unwrap();let sol=solve(&ds,&[e],&[0]).unwrap();assert!(sol.complete&&sol.alt.is_none()&&sol.first.unwrap()[0]==42&&sol.nodes<2000);}
 #[test]fn alternative_with_many_hidden(){let ds=vec![(0,1000);24];let e=parse("v0 i42 ge",24).unwrap();let sol=solve(&ds,&[e],&[0]).unwrap();assert!(sol.alt.is_some());}
 #[test]fn compare_bruteforce(){let mut seed=42u64;for _ in 0..1000{seed=seed.wrapping_mul(6364136223846793005).wrapping_add(1);let a=((seed>>24)%9)as i128-4;let b=((seed>>32)%9)as i128-4;let k=((seed>>40)%19)as i128-9;let expr=parse(&format!("v0 i{a} mul v1 i{b} mul add i{k} eq"),2).unwrap();let s=solve(&[(-3,3),(-3,3)],&[expr],&[0,1]).unwrap();let brute:Vec<_>=(-3..=3).flat_map(|x|(-3..=3).filter_map(move|y|if a*x+b*y==k{Some(vec![x,y])}else{None})).collect();assert_eq!(s.first.is_some(),!brute.is_empty());if let Some(x)=s.first{assert!(brute.contains(&x))}assert_eq!(s.alt.is_some(),brute.len()>1);}}
}
