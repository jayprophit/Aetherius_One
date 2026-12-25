import unittest
from harness import ternary as t
class T(unittest.TestCase):
 def test_roundtrip_and_ops(self):
  for n in range(-40,41): self.assertEqual(t.balanced_to_int(t.int_to_balanced(n)),n)
  self.assertEqual(t.int_to_balanced(5),[1,-1,-1]) # 9-3-1
  self.assertEqual(t.add([1],[1]),[1,-1])
  self.assertEqual(t.multiply([1,1],[-1,0]),[-1,-1,0])
  self.assertEqual(t.negate([1,-1,0]),[-1,1,0])
 def test_unbalanced_and_errors(self):
  self.assertEqual(t.from_unbalanced([1,2,0]),15); self.assertEqual(t._int_to_unbalanced(15),[1,2,0])
  with self.assertRaises(ValueError): t.validate_digits([2],True)
  with self.assertRaises(ValueError): t.validate_digits([-1],False)
  with self.assertRaises(ValueError): t.validate_digits([],True)
  with self.assertRaises(ValueError): t.validate_digits([True],True)
  self.assertEqual(t.canonical([0,0,1,-1]),[1,-1]); self.assertEqual(t.canonical([0,0]),[0])
  with self.assertRaises(ValueError): t.canonical([],True)
  with self.assertRaises(ValueError): t.int_to_balanced(3**10001)
  self.assertEqual(t.int_to_balanced(t.MAX_ABS), [1]*t.MAX_DIGITS)
  with self.assertRaises(ValueError): t.int_to_balanced(t.MAX_ABS+1)
  with self.assertRaises(ValueError): t.int_to_balanced(-t.MAX_ABS-1)
  with self.assertRaises(ValueError): t.balanced_to_int([0]*(t.MAX_DIGITS+1))
  with self.assertRaises(ValueError): t.from_unbalanced([0]*(t.MAX_DIGITS+1))
  self.assertEqual(t.negate([0,0,1]),[-1])
  with self.assertRaises(ValueError): t.negate([0]*(t.MAX_DIGITS+1))
  with self.assertRaises(ValueError): t.add(t.int_to_balanced(t.MAX_ABS),t.int_to_balanced(1))
  with self.assertRaises(ValueError): t.multiply(t.int_to_balanced(t.MAX_ABS),t.int_to_balanced(2))
 def test_public_validation_bound(self):
  for balanced in (True,False):
   self.assertEqual(t.validate_digits([0]*t.MAX_DIGITS,balanced),[0]*t.MAX_DIGITS)
   with self.assertRaises(ValueError): t.validate_digits([0]*(t.MAX_DIGITS+1),balanced)
 def test_unsigned_arithmetic_and_roundtrip(self):
  for n in range(81): self.assertEqual(t.from_unbalanced(t.int_to_unbalanced(n)),n)
  for a in range(20):
   for b in range(20):
    aa=[0]+t.int_to_unbalanced(a); bb=t.int_to_unbalanced(b)
    self.assertEqual(t.add_unbalanced(aa,bb),t.int_to_unbalanced(a+b))
    self.assertEqual(t.multiply_unbalanced(aa,bb),t.int_to_unbalanced(a*b))
  self.assertEqual(t.add_unbalanced([2],[2]),[1,1])
  self.assertEqual(t.multiply_unbalanced([2],[2]),[1,1])
  self.assertEqual(t.multiply_unbalanced([0,0],[2]),[0])
  self.assertEqual(t.int_to_unbalanced(t.MAX_UNBALANCED),[2]*t.MAX_DIGITS)
  with self.assertRaises(ValueError): t.int_to_unbalanced(t.MAX_UNBALANCED+1)
  with self.assertRaises(ValueError): t.int_to_unbalanced(-1)
  with self.assertRaises(ValueError): t.int_to_unbalanced(True)
  with self.assertRaises(ValueError): t.add_unbalanced([2]*t.MAX_DIGITS,[1])
  with self.assertRaises(ValueError): t.multiply_unbalanced([2]*t.MAX_DIGITS,[2])
  with self.assertRaises(ValueError): t.add_unbalanced([-1],[1])
  with self.assertRaises(ValueError): t.multiply_unbalanced([1],[3])
if __name__=="__main__": unittest.main()
