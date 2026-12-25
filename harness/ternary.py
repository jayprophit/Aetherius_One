"""Deterministic software balanced-ternary arithmetic (INF-411/412/414 core)."""
TRITS=(-1,0,1)
MAX_DIGITS = 10000
MAX_UNBALANCED = 3 ** MAX_DIGITS - 1
MAX_ABS = MAX_UNBALANCED // 2
def validate_digits(digits,balanced=True):
    if not isinstance(digits,(list,tuple)) or not digits: raise ValueError("non-empty trit sequence required")
    if len(digits)>MAX_DIGITS: raise ValueError("trit sequence exceeds limit")
    for d in digits:
        if not isinstance(d,int) or isinstance(d,bool): raise ValueError("trit must be integer")
        if balanced and d not in TRITS: raise ValueError("balanced trit must be -1,0,1")
        if not balanced and d not in (0,1,2): raise ValueError("unbalanced trit must be 0,1,2")
    return list(digits)
def int_to_balanced(n):
    if not isinstance(n,int) or isinstance(n,bool): raise ValueError("integer input required")
    if abs(n) > MAX_ABS: raise ValueError("integer exceeds ternary size limit")
    if n==0: return [0]
    sign=1 if n>0 else -1; n=abs(n); out=[]
    while n:
        r=n%3
        if r==0: out.append(0); n//=3
        elif r==1: out.append(1); n=(n-1)//3
        else: out.append(-1); n=(n+1)//3
    return [sign*x for x in reversed(out)]
def balanced_to_int(digits):
    ds=_check_len(validate_digits(digits,True)); v=0
    for d in ds: v=v*3+d
    return v
def _check_len(ds):
    if len(ds)>MAX_DIGITS: raise ValueError("trit sequence exceeds limit")
    return ds
def canonical(digits,balanced=True):
    ds=_check_len(validate_digits(digits,balanced))
    i=0
    while i<len(ds)-1 and ds[i]==0: i+=1
    return ds[i:]
def to_unbalanced(digits):
    return int_to_unbalanced(balanced_to_int(digits))
def int_to_unbalanced(n):
    if not isinstance(n,int) or isinstance(n,bool): raise ValueError("integer input required")
    if n<0: raise ValueError("unbalanced conversion requires non-negative integer")
    if n > MAX_UNBALANCED: raise ValueError("integer exceeds unbalanced size limit")
    if n==0: return [0]
    out=[]
    while n: out.append(n%3); n//=3
    return list(reversed(out))
def _int_to_unbalanced(n):
    """Compatibility for existing callers; prefer int_to_unbalanced."""
    return int_to_unbalanced(n)
def from_unbalanced(digits):
    ds=_check_len(validate_digits(digits,False)); v=0
    for d in ds: v=v*3+d
    return v
def add(a,b):
    return int_to_balanced(balanced_to_int(a)+balanced_to_int(b))
def multiply(a,b):
    return int_to_balanced(balanced_to_int(a)*balanced_to_int(b))
def add_unbalanced(a,b):
    """Unsigned base-3 addition with canonical output and bounded overflow."""
    return int_to_unbalanced(from_unbalanced(a)+from_unbalanced(b))
def multiply_unbalanced(a,b):
    """Unsigned base-3 multiplication with canonical output and bounded overflow."""
    return int_to_unbalanced(from_unbalanced(a)*from_unbalanced(b))
def negate(a):
    ds=_check_len(validate_digits(a,True)); return canonical([-x for x in ds],True)
