(module
 (func (export "aw_turn_check") (param i64 i64 i64 i64 i64) (result i64) i64.const 0)
 (func (export "aw_transfer_check") (param i64 i64 i64 i64 i64) (result i64) i64.const 0)
 (func (export "aw_advance_field") (param $kind i64) (param $y i64) (param $r i64) (param $target i64) (param $field i64) (result i64)
  local.get $kind i64.eqz
  if (result i64)
   local.get $field i64.eqz
   if (result i64) i64.const 2000 else i64.const 1 end
  else
   local.get $r i64.const 1000 i64.eq
   if (result i64) i64.const -1
   else
    local.get $kind i64.const 6 i64.eq
    if (result i64)
     local.get $field i64.eqz if (result i64) local.get $y else i64.const 0 end
    else i64.const 9999 end
   end
  end)
 (func (export "aw_collect_field") (param i64 i64 i64 i64 i64) (result i64) unreachable)
 (func (export "aw_money_post_field") (param $old i64) (param $credit i64) (param $debit i64) (param $field i64) (result i64)
  local.get $old i64.const 1000000000000 i64.gt_u
  local.get $credit i64.const 1000000000000 i64.gt_u i32.or
  local.get $debit i64.const 1000000000000 i64.gt_u i32.or
  local.get $field i64.const 1 i64.gt_u i32.or
  local.get $credit i64.eqz i32.eqz local.get $debit i64.eqz i32.eqz i32.and i32.or
  local.get $debit local.get $old i64.gt_u i32.or
  local.get $credit i64.const 1000000000000 local.get $old i64.sub i64.gt_u i32.or
  if (result i64) i64.const -1
  else
    local.get $field i64.eqz
    if (result i64) local.get $old local.get $credit i64.add local.get $debit i64.sub
    else i64.const 0 end
  end)
 (func (export "aw_money_move_field") (param $donor i64) (param $recipient i64) (param $amount i64) (param $field i64) (result i64)
  local.get $donor i64.const 1000000000000 i64.gt_u
  local.get $recipient i64.const 1000000000000 i64.gt_u i32.or
  local.get $amount i64.const 1000000000000 i64.gt_u i32.or
  local.get $field i64.const 1 i64.gt_u i32.or
  local.get $amount i64.eqz i32.or
  local.get $amount local.get $donor i64.gt_u i32.or
  local.get $amount i64.const 1000000000000 local.get $recipient i64.sub i64.gt_u i32.or
  if (result i64) i64.const -1
  else
    local.get $field i64.eqz
    if (result i64) local.get $donor local.get $amount i64.sub
    else local.get $recipient local.get $amount i64.add end
  end)

 (func (export "aw_money_borrow_field") (param $old i64) (param $deficit i64) (param $reserved i64) (param $field i64) (result i64)
  (local $amount i64) (local $room i64)
  local.get $old i64.const 1000000000000 i64.gt_u
  local.get $deficit i64.const 1000000000000 i64.gt_u i32.or
  local.get $reserved i64.eqz i32.eqz i32.or
  local.get $field i64.const 1 i64.gt_u i32.or
  if (result i64) i64.const -1
  else
    local.get $old i64.const 3000000 i64.ge_u
    if i64.const 0 local.set $amount
    else
      i64.const 3000000 local.get $old i64.sub local.set $room
      local.get $deficit i64.const 1200000 local.get $deficit i64.const 1200000 i64.le_u select local.set $amount
      local.get $amount local.get $room local.get $amount local.get $room i64.le_u select local.set $amount
    end
    local.get $field i64.eqz
    if (result i64) local.get $old local.get $amount i64.add else local.get $amount end
  end)
)
