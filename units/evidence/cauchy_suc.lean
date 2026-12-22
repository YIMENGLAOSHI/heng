
def converges (f : Nat -> Nat) (a : Nat) : Prop :=
  forall e : Nat, Exists (fun N => forall n : Nat, N <= n ->
    And (Nat.le (f n - a) e) (Nat.le (a - f n) e))

theorem suc_converges {f : Nat -> Nat} {a : Nat} (h : converges f a) :
    converges (fun n => Nat.succ (f n)) (Nat.succ a) :=
  fun e => match h e with
  | ⟨N, gN⟩ => ⟨N, fun m hm =>
      match gN m hm with
      | ⟨p1, p2⟩ =>
          ⟨Nat.le_trans (Nat.le_of_eq (Nat.succ_sub_succ (f m) a)) p1,
           Nat.le_trans (Nat.le_of_eq (Nat.succ_sub_succ a (f m))) p2⟩⟩
