with Authority; use Authority;
package body Authority_Wasm with SPARK_Mode => On is
   function Turn_Check (Kind, OY, NY, ORV, NRV : N) return N is
   begin
      if Kind not in 0 .. 1 then return 0; end if;
      if Turn_Allowed (Turn_Kind'Val (Kind), OY, NY, ORV, NRV) then
         return 1;
      end if;
      return 0;
   end Turn_Check;
   function Transfer_Check (D, R, A, ND, NR : N) return N is
   begin
      if Transfer_Receipt_Allowed (D, R, A, ND, NR) then return 1; end if;
      return 0;
   end Transfer_Check;
   function Advance_Field (Kind, Y, R, Target, Field : N) return N is
      NY, NR : N;
      Accepted : Boolean;
   begin
      if Kind not in 0 .. 6 or else Field not in 0 .. 1 then return -1; end if;
      Advance (Operation'Val (Kind), Y, R, Target, NY, NR, Accepted);
      if not Accepted then return -1; end if;
      if Field = 0 then return NY; end if;
      return NR;
   end Advance_Field;
   function Collect_Field (Clock, Now, Seq, Skipped, Field : N) return N is
      NC, NS, NK, Count : N;
      Accepted : Boolean;
   begin
      if Field not in 0 .. 3 then return -1; end if;
      Collect (Clock, Now, Seq, Skipped, NC, NS, NK, Count, Accepted);
      if not Accepted then return -1; end if;
      case Field is
         when 0 => return NC;
         when 1 => return NS;
         when 2 => return NK;
         when others => return Count;
      end case;
   end Collect_Field;
   function Money_Post_Field (Old, Credit, Debit, Field : N) return N is
      Next : N;
      Accepted : Boolean;
   begin
      if Field not in 0 .. 1 then return -1; end if;
      Post_Money (Old, Credit, Debit, Next, Accepted);
      if not Accepted then return -1; end if;
      if Field = 0 then return Next; end if;
      return 0;
   end Money_Post_Field;

   function Money_Move_Field (Donor, Recipient, Amount, Field : N) return N is
      Next_Donor, Next_Recipient : N;
      Accepted : Boolean;
   begin
      if Field not in 0 .. 1 then return -1; end if;
      Move_Money (Donor, Recipient, Amount, Next_Donor, Next_Recipient, Accepted);
      if not Accepted then return -1; end if;
      if Field = 0 then return Next_Donor; end if;
      return Next_Recipient;
   end Money_Move_Field;
   function Money_Borrow_Field (Old, Deficit, Reserved, Field : N) return N is
      Next, Borrowed : N;
      Accepted : Boolean;
   begin
      if Field not in 0 .. 1 then return -1; end if;
      Borrow_Consumer (Old, Deficit, Reserved, Next, Borrowed, Accepted);
      if not Accepted then return -1; end if;
      if Field = 0 then return Next; end if;
      return Borrowed;
   end Money_Borrow_Field;
end Authority_Wasm;
