package body Authority with SPARK_Mode => On is
   function Turn_Allowed
     (Kind : Turn_Kind;
      Old_Year, New_Year, Old_Revision, New_Revision : Number)
      return Boolean
   is
   begin
      if Old_Year not in Game_Year or else New_Year not in Game_Year
        or else Old_Revision not in Revision or else New_Revision not in Revision
      then
         return False;
      end if;
      if Old_Revision = Revision'Last or else New_Revision /= Old_Revision + 1 then
         return False;
      end if;
      case Kind is
         when Annual =>
            return Old_Year < Game_Year'Last and then New_Year = Old_Year + 1;
         when Non_Annual =>
            return New_Year = Old_Year;
      end case;
   end Turn_Allowed;

   function Transfer_Allowed
     (Donor, Recipient, Amount : Money_Cents) return Boolean
   is
   begin
      if Amount = 0 or else Donor < Amount then
         return False;
      end if;
      return Recipient <= Money_Cents'Last - Amount;
   end Transfer_Allowed;

   procedure Transfer
     (Donor, Recipient : in out Money_Cents;
      Amount : Money_Cents; Accepted : out Boolean)
   is
   begin
      Accepted := Transfer_Allowed (Donor, Recipient, Amount);
      if Accepted then
         Donor := Donor - Amount;
         Recipient := Recipient + Amount;
      end if;
   end Transfer;

   function Transfer_Receipt_Allowed
     (Old_Donor, Old_Recipient, Amount, New_Donor, New_Recipient : Number)
      return Boolean
   is
      Donor, Recipient : Money_Cents;
      Accepted : Boolean;
   begin
      if Old_Donor not in Money_Cents or else Old_Recipient not in Money_Cents
        or else Amount not in Money_Cents
        or else New_Donor not in Money_Cents or else New_Recipient not in Money_Cents
      then
         return False;
      end if;
      Donor := Old_Donor;
      Recipient := Old_Recipient;
      Transfer (Donor, Recipient, Amount, Accepted);
      return Accepted and then New_Donor = Donor and then New_Recipient = Recipient;
   end Transfer_Receipt_Allowed;
   procedure Post_Money (Old, Credit, Debit : Number;
                         Next : out Number; Accepted : out Boolean) is
   begin
      Next := Old;
      Accepted := Posting_Allowed (Old, Credit, Debit);
      if Accepted then
         Next := Old + Credit - Debit;
      end if;
   end Post_Money;

   procedure Move_Money (Donor, Recipient, Amount : Number;
                         Next_Donor, Next_Recipient : out Number;
                         Accepted : out Boolean) is
   begin
      Next_Donor := Donor;
      Next_Recipient := Recipient;
      Accepted := Move_Allowed (Donor, Recipient, Amount);
      if Accepted then
         Next_Donor := Donor - Amount;
         Next_Recipient := Recipient + Amount;
      end if;
   end Move_Money;

   procedure Borrow_Consumer (Old, Deficit, Reserved : Number;
                              Next, Borrowed : out Number;
                              Accepted : out Boolean) is
   begin
      Next := Old;
      Borrowed := 0;
      Accepted := Borrow_Request_Allowed (Old, Deficit, Reserved);
      if Accepted then
         Borrowed := Consumer_Borrowing (Old, Deficit);
         Next := Old + Borrowed;
      end if;
   end Borrow_Consumer;

   procedure Advance (Kind : Operation; Y, R, Target : Number;
                      Next_Y, Next_R : out Number; Accepted : out Boolean) is
   begin
      Next_Y := Y;
      Next_R := R;
      Accepted := Legal (Kind, Y, R, Target);
      if not Accepted then
         return;
      end if;
      if Kind not in Tick | Hold then
         Next_R := R + 1;
      end if;
      case Kind is
         when Start | New_Life => Next_Y := 2000;
         when Resume           => Next_Y := Target;
         when Year | Tick      => Next_Y := Y + 1;
         when Same | Hold      => null;
      end case;
   end Advance;

   procedure Collect (Clock, Now, Seq, Skipped : Number;
                      Next_Clock, Next_Seq, Next_Skipped, Count : out Number;
                      Accepted : out Boolean) is
      Slots : Number;
   begin
      Next_Clock := Clock;
      Next_Seq := Seq;
      Next_Skipped := Skipped;
      Count := 0;
      Accepted := Due (Clock, Now, Seq, Skipped);
      if Accepted then
         Slots := (Now - Clock) / Interval;
         Count := Number'Min (4, Slots);
         Next_Clock := Clock + Slots * Interval;
         Next_Seq := Seq + Count;
         Next_Skipped := Number'Min (Seconds'Last, Skipped + (Slots - Count));
      end if;
   end Collect;
end Authority;
