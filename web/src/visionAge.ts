// The returned age already includes inference. Only the remainder of
// the round trip can add delay. Remote reads have no local inference.
export function ageAtReceipt(age: number, elapsed: number, processing: number) {
  return Math.ceil(age + Math.max(0, elapsed - processing));
}
