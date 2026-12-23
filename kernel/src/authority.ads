package Authority with SPARK_Mode => On is
   -- Fixed-width values at the boundary; no wraparound, floating-point or I/O.
   type Number is range -(2 ** 63) .. 2 ** 63 - 1;
   subtype Game_Year is Number range 1800 .. 5000;
   subtype Revision is Number range 1 .. 1000;
   subtype Money_Cents is Number range 0 .. 1_000_000_000_000;
   type Turn_Kind is (Annual, Non_Annual);

   function Turn_Allowed
     (Kind : Turn_Kind;
      Old_Year, New_Year, Old_Revision, New_Revision : Number)
      return Boolean
     with Global => null,
          Post =>
            Turn_Allowed'Result =
              (Old_Year in Game_Year and then New_Year in Game_Year
               and then Old_Revision in Revision and then New_Revision in Revision
               and then Old_Revision < Revision'Last
               and then New_Revision = Old_Revision + 1
               and then
                 (if Kind = Annual then
                    Old_Year < Game_Year'Last and then New_Year = Old_Year + 1
                  else New_Year = Old_Year));

   function Transfer_Allowed
     (Donor, Recipient, Amount : Money_Cents) return Boolean
     with Global => null,
          Post => Transfer_Allowed'Result =
            (Amount > 0 and then Donor >= Amount
             and then Recipient <= Money_Cents'Last - Amount);

   procedure Transfer
     (Donor, Recipient : in out Money_Cents;
      Amount : Money_Cents; Accepted : out Boolean)
     with Global => null, Always_Terminates,
          Depends => (Donor => (Donor, Recipient, Amount),
                      Recipient => (Donor, Recipient, Amount),
                      Accepted => (Donor, Recipient, Amount)),
          Contract_Cases =>
            (Transfer_Allowed (Donor, Recipient, Amount) =>
               Accepted
               and then Donor = Donor'Old - Amount
               and then Recipient = Recipient'Old + Amount
               and then Donor + Recipient = Donor'Old + Recipient'Old,
             others =>
               not Accepted and then Donor = Donor'Old
               and then Recipient = Recipient'Old);

   function Transfer_Receipt_Allowed
     (Old_Donor, Old_Recipient, Amount, New_Donor, New_Recipient : Number)
      return Boolean
     with Global => null,
          Post => Transfer_Receipt_Allowed'Result =
            (Old_Donor in Money_Cents and then Old_Recipient in Money_Cents
             and then Amount in Money_Cents
             and then New_Donor in Money_Cents and then New_Recipient in Money_Cents
             and then Transfer_Allowed (Old_Donor, Old_Recipient, Amount)
             and then New_Donor = Old_Donor - Amount
             and then New_Recipient = Old_Recipient + Amount
             and then New_Donor + New_Recipient = Old_Donor + Old_Recipient);
   -- External postings are one direction only. This deliberately does not decide
   -- whether a game rule deserves the credit or debit; the caller owns provenance.
   function Posting_Allowed (Old, Credit, Debit : Number) return Boolean is
     (Old in Money_Cents and then Credit in Money_Cents
      and then Debit in Money_Cents
      and then (Credit = 0 or else Debit = 0)
      and then Debit <= Old
      and then Credit <= Money_Cents'Last - Old)
     with Global => null;

   procedure Post_Money (Old, Credit, Debit : Number;
                         Next : out Number; Accepted : out Boolean)
     with Global => null, Always_Terminates,
          Depends => ((Next, Accepted) => (Old, Credit, Debit)),
          Contract_Cases =>
            (Posting_Allowed (Old, Credit, Debit) =>
               Accepted and then Next in Money_Cents
               and then Next = Old + Credit - Debit,
             not Posting_Allowed (Old, Credit, Debit) =>
               not Accepted and then Next = Old);

   function Move_Allowed (Donor, Recipient, Amount : Number) return Boolean is
     (Donor in Money_Cents and then Recipient in Money_Cents
      and then Amount in Money_Cents
      and then Transfer_Allowed (Donor, Recipient, Amount))
     with Global => null;

   procedure Move_Money (Donor, Recipient, Amount : Number;
                         Next_Donor, Next_Recipient : out Number;
                         Accepted : out Boolean)
     with Global => null, Always_Terminates,
          Depends => ((Next_Donor, Next_Recipient, Accepted) =>
                        (Donor, Recipient, Amount)),
          Contract_Cases =>
            (Move_Allowed (Donor, Recipient, Amount) =>
               Accepted and then Next_Donor in Money_Cents
               and then Next_Recipient in Money_Cents
               and then Next_Donor = Donor - Amount
               and then Next_Recipient = Recipient + Amount
               and then Next_Donor + Next_Recipient = Donor + Recipient,
             not Move_Allowed (Donor, Recipient, Amount) =>
               not Accepted and then Next_Donor = Donor
               and then Next_Recipient = Recipient);

   Consumer_Limit : constant Money_Cents := 3_000_000;
   Annual_Borrow_Limit : constant Money_Cents := 1_200_000;

   function Consumer_Borrowing (Old, Deficit : Money_Cents) return Money_Cents is
     (if Old >= Consumer_Limit then 0
      else Number'Min (Deficit, Number'Min (Annual_Borrow_Limit,
                                         Consumer_Limit - Old)))
     with Global => null;

   function Borrow_Request_Allowed (Old, Deficit, Reserved : Number) return Boolean is
     (Old in Money_Cents and then Deficit in Money_Cents and then Reserved = 0)
     with Global => null;

   procedure Borrow_Consumer (Old, Deficit, Reserved : Number;
                              Next, Borrowed : out Number;
                              Accepted : out Boolean)
     with Global => null, Always_Terminates,
          Depends => ((Next, Borrowed, Accepted) => (Old, Deficit, Reserved)),
          Contract_Cases =>
            (Borrow_Request_Allowed (Old, Deficit, Reserved) =>
               Accepted and then Borrowed = Consumer_Borrowing (Old, Deficit)
               and then Borrowed in 0 .. Annual_Borrow_Limit
               and then Borrowed <= Deficit
               and then Next = Old + Borrowed and then Next in Money_Cents
               and then (if Old >= Consumer_Limit then Borrowed = 0
                         else Next <= Consumer_Limit),
             others => not Accepted and then Borrowed = 0 and then Next = Old);

   -- Local file revisions are content digests outside this numeric protocol.
   type Operation is (Start, New_Life, Resume, Year, Same, Tick, Hold);
   subtype Seconds is Number range 0 .. 4_102_444_800;
   subtype Cursor is Number range 0 .. 1_000_000;
   Interval : constant Number := 14_400;

   function Legal (Kind : Operation; Y, R, Target : Number) return Boolean is
     (case Kind is
        when Start => Y = 0 and R = 0 and Target = 0,
        when Tick | Hold =>
          Y in Game_Year and R = 0 and Target = 0
          and (Kind /= Tick or Y < Game_Year'Last),
        when others =>
          Y in Game_Year and R in Revision and R < Revision'Last
          and (if Kind = Resume then Target in Game_Year else Target = 0)
          and (Kind /= Year or Y < Game_Year'Last))
     with Global => null;

   procedure Advance (Kind : Operation; Y, R, Target : Number;
                      Next_Y, Next_R : out Number; Accepted : out Boolean)
     with Global => null, Always_Terminates,
          Depends => ((Next_Y, Next_R, Accepted) => (Kind, Y, R, Target)),
          Contract_Cases =>
            (Legal (Kind, Y, R, Target) =>
               Accepted and then Next_Y in Game_Year
               and then Next_Y = (case Kind is
                                    when Start | New_Life => 2000,
                                    when Resume => Target,
                                    when Year | Tick => Y + 1,
                                    when Same | Hold => Y)
               and then Next_R = (if Kind in Tick | Hold then 0 else R + 1)
               and then Next_R in 0 .. Revision'Last,
             not Legal (Kind, Y, R, Target) =>
               not Accepted and then Next_Y = Y and then Next_R = R);

   function Due (Clock, Now, Seq, Skipped : Number) return Boolean is
     (Clock in Seconds and then Now in Seconds and then Seq in Cursor
      and then Skipped in Seconds and then Now >= Clock + Interval
      and then Seq <= Cursor'Last - Number'Min (4, (Now - Clock) / Interval))
     with Global => null;

   procedure Collect (Clock, Now, Seq, Skipped : Number;
                      Next_Clock, Next_Seq, Next_Skipped, Count : out Number;
                      Accepted : out Boolean)
     with Global => null, Always_Terminates,
          Depends => ((Next_Clock, Next_Seq, Next_Skipped, Count, Accepted) =>
                        (Clock, Now, Seq, Skipped)),
          Contract_Cases =>
            (Due (Clock, Now, Seq, Skipped) =>
               Accepted and then Next_Clock in Seconds
               and then Next_Clock = Clock + ((Now - Clock) / Interval) * Interval
               and then Next_Clock <= Now and then Now - Next_Clock < Interval
               and then Count = Number'Min (4, (Now - Clock) / Interval)
               and then Count in 1 .. 4 and then Next_Seq in Cursor
               and then Next_Seq = Seq + Count and then Next_Skipped in Seconds
               and then Next_Skipped =
                 Number'Min (Seconds'Last, Skipped + (Now - Clock) / Interval - Count),
             not Due (Clock, Now, Seq, Skipped) =>
               not Accepted and then Count = 0 and then Next_Clock = Clock
               and then Next_Seq = Seq and then Next_Skipped = Skipped);
end Authority;
