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
 (func (export "aw_collect_field") (param i64 i64 i64 i64 i64) (result i64) unreachable))
