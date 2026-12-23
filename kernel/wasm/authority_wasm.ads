with Authority;
package Authority_Wasm with SPARK_Mode => On is
   subtype N is Authority.Number;
   function Turn_Check (Kind, OY, NY, ORV, NRV : N) return N
     with Export, Convention => C, External_Name => "aw_turn_check";
   function Transfer_Check (D, R, A, ND, NR : N) return N
     with Export, Convention => C, External_Name => "aw_transfer_check";
   function Advance_Field (Kind, Y, R, Target, Field : N) return N
     with Export, Convention => C, External_Name => "aw_advance_field";
   function Collect_Field (Clock, Now, Seq, Skipped, Field : N) return N
     with Export, Convention => C, External_Name => "aw_collect_field";
   function Money_Post_Field (Old, Credit, Debit, Field : N) return N
     with Export, Convention => C, External_Name => "aw_money_post_field";
   function Money_Move_Field (Donor, Recipient, Amount, Field : N) return N
     with Export, Convention => C, External_Name => "aw_money_move_field";
   function Money_Borrow_Field (Old, Deficit, Reserved, Field : N) return N
     with Export, Convention => C, External_Name => "aw_money_borrow_field";
end Authority_Wasm;
