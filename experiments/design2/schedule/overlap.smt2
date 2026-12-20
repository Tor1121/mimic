; One transfer, one shared word, integer clocks. Each line of reasoning
; below has its own proof against the corresponding hardware.
(set-logic QF_LIA)
(declare-const words Int)
(declare-const address Int)
(declare-const reads Int)
(declare-const pushes Int)
(declare-const fetched Int)
(declare-const sent Int)
(declare-const written Int)
; The transmit stream ends just past the last word. The receive stream
; starts at zero. Pick any address in both.
(define-fun start () Int (- 1024 words))
(define-fun index () Int (- address start))
(assert (and (<= 36 words 763) (<= start address 760)))
; The controller writes in order and only writes data already supplied
; by the receive queue. Each push costs 16 bits with 32 bits of credit.
(assert (>= pushes (+ address 1)))
(assert (<= (* 16 pushes) (+ reads 32)))
(assert (<= (* 47 reads) (+ (* 10 written) 101)))
; The first word leaves the send queue by clock 31. The second takes
; 82 more clocks. Every further word needs at most 77.
(assert (<= sent (ite (= index 0) 31 (+ 113 (* 77 (- index 1))))))
; The store reads each transmit word before the sender consumes it.
(assert (<= fetched sent))
(define-fun lead () Int (- written fetched))
; A smaller separation is impossible.
(push 1)
(assert (< lead 18608))
(check-sat)
(pop 1)
; The inequalities alone allow equality. They need not all be tight
; on the same physical packet.
(assert (= lead 18608))
(check-sat)
(get-value (words address index fetched written lead))
