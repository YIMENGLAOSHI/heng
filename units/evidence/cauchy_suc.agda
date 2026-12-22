module cauchy_suc where

open import Agda.Builtin.Nat using (Nat; zero; suc; _-_)

data _≤_ : Nat → Nat → Set where
  z≤n : {n : Nat} → zero ≤ n
  s≤s : {m n : Nat} → m ≤ n → suc m ≤ suc n

record Pair (A B : Set) : Set where
  constructor _and_
  field
    fst : A
    snd : B
open Pair public

record Sig {A : Set} (B : A → Set) : Set where
  constructor pairS
  field
    fstS : A
    sndS : B fstS
open Sig public

Converges : (Nat → Nat) → Nat → Set
Converges f a = (ε : Nat) → Sig λ N → ((n : Nat) → N ≤ n → Pair ((f n - a) ≤ ε) ((a - f n) ≤ ε))

suc-converges : {f : Nat → Nat} {a : Nat} → Converges f a → Converges (λ n → suc (f n)) (suc a)
suc-converges {f} {a} h ε with h ε
... | pairS N gN = pairS N (λ m hm → gN m hm)
