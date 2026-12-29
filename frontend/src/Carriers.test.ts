import { describe, expect, it } from 'vitest'

import { readAmount } from './Carriers'

describe('AC-R4: an amount is read as written, or refused', () => {
  it.each([['1250.50', '1250.50'], ['$1,250', '1250'], [' 990 ', '990'], ['0.05', '0.05']])('%s', (text, out) => expect(readAmount(text)).toBe(out))
  it.each(['', '12a', '1,25', '1.005', '-5', '0', '0.00', '1 250'])('refuses %s', (text) => expect(readAmount(text)).toBeNull())
})
