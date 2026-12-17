; Clock part of the proof. D is in 1/256 clock, f is the fractional
; accumulator at the delimiter IN. E is the only synchronized falling
; edge (or arbitrarily late). S is the start of the sender's ACK slot.
(set-logic QF_LIA)
(declare-const D Int)
(declare-const f Int)
(declare-const E Int)
(declare-const S Int)
(define-fun H () Int (div (+ (div D 256) 1) 2))
(define-fun B () Int (div (* 8 D) 256))
(assert (and (<= 256 D 16777216) (<= 0 f 255) (>= E 3)
             (<= 1 S (div (+ (* 8 D) 255) 256))))

; The RTL induction proves that the fixed-point countdown loses 256 per
; clock and gains D at a tick. Thus adjacent tick dates differ by D.
; A fall on the tick still executes it. A fall strictly before the next
; tick replaces that next date, clearing the accumulated fraction.
(define-fun advance ((q Int)) Int
  (ite (and (<= q (+ (* 256 E) 255)) (< (+ (* 256 E) 255) (+ q D)))
       (* 256 (+ E H)) (+ q D)))
(define-fun q0 () Int (+ 512 f))
(declare-const q1 Int)
(assert (= q1 (advance q0)))
(declare-const q2 Int)
(assert (= q2 (advance q1)))
(declare-const q3 Int)
(assert (= q3 (advance q2)))
(declare-const q4 Int)
(assert (= q4 (advance q3)))
(declare-const q5 Int)
(assert (= q5 (advance q4)))
(declare-const q6 Int)
(assert (= q6 (advance q5)))
(declare-const q7 Int)
(assert (= q7 (advance q6)))
(declare-const q8 Int)
(assert (= q8 (advance q7)))
(declare-const q9 Int)
(assert (= q9 (advance q8)))
(declare-const q10 Int)
(assert (= q10 (advance q9)))

; Check the premises have a model before looking for a violation.
(check-sat-using smt)

; Pads observed on the following clock. Ask for any counterexample.
(define-fun drive () Int (+ 1 (div q2 256)))
(define-fun release () Int (+ 1 (div q10 256)))
(define-fun inside () Int (ite (> S B) S B))
(assert (not (and
  (<= (+ 3 H (div D 256)) drive (+ 2 H (div (+ (* 2 D) 255) 256)))
  ; Release cannot precede the earliest sum of two free-running
  ; intervals on either side of a fall. The pair lengths sum to nine.
  (or (>= release (+ 3 H (div (* 9 D) 256)))
      (>= release (+ 3 H (div D 256) (div (* 8 D) 256)))
      (>= release (+ 3 H (div (* 2 D) 256) (div (* 7 D) 256)))
      (>= release (+ 3 H (div (* 3 D) 256) (div (* 6 D) 256)))
      (>= release (+ 3 H (div (* 4 D) 256) (div (* 5 D) 256))))
  (<= release (+ 2 H (div (+ (* 10 D) 255) 256)))
  (<= S inside) (< inside (+ S B))
  (<= drive inside) (< inside release)
  (<= release (+ S (div (* 14 D) 256)))
  (=> (<= S (div (+ (* 3 D) 255) 256))
      (and (<= drive (+ S (div (* 6 D) 256))) (< (+ S (div (* 6 D) 256)) release)))
  (=> (<= S (div (* 5 D) 512))
      (and (< (- S (div (+ D 255) 256)) drive)
           (<= drive (+ S (div (* 6 D) 256)))
           (< (+ S (div (* 7 D) 256)) release))))))
(check-sat-using smt)
