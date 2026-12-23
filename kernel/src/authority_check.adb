with Ada.Command_Line;
with Ada.Text_IO;
with Authority;
procedure Authority_Check is
   use Ada.Command_Line;
   use Authority;
   function Value (Index : Positive) return Number is
      Arg : constant String := Argument (Index);
      N : constant Number := Number'Value (Arg);
      Image : constant String := Number'Image (N);
   begin
      if (N >= 0 and then Arg /= Image (2 .. Image'Last)) or else
         (N < 0 and then Arg /= Image)
      then
         raise Constraint_Error;
      end if;
      return N;
   end Value;
   Accepted : Boolean := False;
   A, B, C, D : Number;
   Kind : Operation;
   procedure Decline is
   begin
      Ada.Text_IO.Put_Line ("DENY");
      Set_Exit_Status (Failure);
   end Decline;
begin
   if Argument_Count = 4 and then Argument (1) = "money_post" then
      Post_Money (Value (2), Value (3), Value (4), A, Accepted);
      if Accepted then
         Ada.Text_IO.Put_Line ("M0" & Number'Image (A) & " 0");
      else
         Decline;
      end if;
      return;
   elsif Argument_Count = 4 and then Argument (1) = "money_transfer" then
      Move_Money (Value (2), Value (3), Value (4), A, B, Accepted);
      if Accepted then
         Ada.Text_IO.Put_Line ("M0" & Number'Image (A) & Number'Image (B));
      else
         Decline;
      end if;
      return;
   elsif Argument_Count = 4 and then Argument (1) = "money_borrow" then
      Borrow_Consumer (Value (2), Value (3), Value (4), A, B, Accepted);
      if Accepted then
         Ada.Text_IO.Put_Line ("M0" & Number'Image (A) & Number'Image (B));
      else
         Decline;
      end if;
      return;
   elsif Argument_Count = 4 then
      if Argument (1) = "start" then Kind := Start;
      elsif Argument (1) = "new" then Kind := New_Life;
      elsif Argument (1) = "resume" then Kind := Resume;
      elsif Argument (1) = "year" then Kind := Year;
      elsif Argument (1) = "same" then Kind := Same;
      elsif Argument (1) = "tick" then Kind := Tick;
      elsif Argument (1) = "hold" then Kind := Hold;
      else Decline; return;
      end if;
      Advance (Kind, Value (2), Value (3), Value (4), A, B, Accepted);
      if Accepted then
         Ada.Text_IO.Put_Line ("M0" & Number'Image (A) & Number'Image (B));
      else
         Decline;
      end if;
      return;
   elsif Argument_Count = 5 and then Argument (1) = "collect" then
      Collect (Value (2), Value (3), Value (4), Value (5), A, B, C, D, Accepted);
      if Accepted then
         Ada.Text_IO.Put_Line ("M0" & Number'Image (A) & Number'Image (B)
                                & Number'Image (C) & Number'Image (D));
      else
         Decline;
      end if;
      return;
   elsif Argument_Count = 5 then
      if Argument (1) = "annual" then
         Accepted := Turn_Allowed (Annual, Value (2), Value (3), Value (4), Value (5));
      elsif Argument (1) = "nonannual" then
         Accepted := Turn_Allowed (Non_Annual, Value (2), Value (3), Value (4), Value (5));
      end if;
   elsif Argument_Count = 6 and then Argument (1) = "transfer" then
      Accepted := Transfer_Receipt_Allowed
        (Value (2), Value (3), Value (4), Value (5), Value (6));
   end if;
   if Accepted then
      Ada.Text_IO.Put_Line ("ALLOW");
      Set_Exit_Status (Success);
   else
      Ada.Text_IO.Put_Line ("DENY");
      Set_Exit_Status (Failure);
   end if;
exception
   when Constraint_Error =>
      Ada.Text_IO.Put_Line ("DENY");
      Set_Exit_Status (Failure);
end Authority_Check;
