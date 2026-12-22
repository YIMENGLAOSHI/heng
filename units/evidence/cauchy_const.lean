
def converges (f : Nat -> Nat) (a : Nat) : Prop :=
  forall e : Nat, Exists (fun N => forall n : Nat, N <= n ->
    And (Nat.le (f n - a) e) (Nat.le (a - f n) e))

theorem const_converges (a : Nat) : converges (fun _ => a) a :=
  fun e => ⟨0, fun _ _ =>
    ⟨Nat.le_trans (Nat.le_of_eq (Nat.sub_self a)) (Nat.zero_le e),
     Nat.le_trans (Nat.le_of_eq (Nat.sub_self a)) (Nat.zero_le e)⟩⟩
