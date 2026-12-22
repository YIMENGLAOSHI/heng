module cauchy_const where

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

sub-self≤ : (n ε : Nat) → (n - n) ≤ ε
sub-self≤ zero    ε = z≤n
sub-self≤ (suc n) ε = sub-self≤ n ε

const-converges : (a : Nat) → Converges (λ _ → a) a
const-converges a ε = pairS zero (λ n _ → sub-self≤ a ε and sub-self≤ a ε)
