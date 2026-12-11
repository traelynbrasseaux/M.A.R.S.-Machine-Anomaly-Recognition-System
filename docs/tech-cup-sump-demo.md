# MARS Tech Cup sump demo

This tabletop demo recirculates water through a clear tote. MARS monitors the pump while it runs at two settings of its built-in flow control.

## Parts

- TotalPond 52217 fountain pump, included ⅜-inch outlet adapter, and about 3 feet of ⅜-inch inside-diameter clear vinyl tubing
- Clear 12-gallon tote, towels, and fresh water
- 12-inch steel brace, 3⅛ × 5-inch steel plate for MARS, two 2-inch Anvil spring clamps, zip ties, and utility shears
- MARS, a compatible USB wall charger, and two cables with USB-C on the MARS end. Choose USB-A or USB-C on the charger end to match the charger.
- A grounded, GFCI-protected 120 V outlet for the pump

## Assemble with the pump unplugged

1. Fit the ⅜-inch outlet adapter to the pump and push the tubing onto the adapter. Route the tubing over the rim with enough slack for a smooth bend.
2. Clamp the steel brace to the inside rim. Position the pump low in the tote with its base flat. Zip-tie its housing snugly against the lower end of the brace. Leave the bottom inlet, flow control, and power cord clear. Dry-fit the height and contact before filling.
3. Lash the wider steel plate tightly to the dry upper end of the brace. Snap MARS onto it with the LED facing visitors and the USB cable slack. Check that the mount stays put when gently nudged.
4. Secure the return hose with the second clamp without pinching it. Aim the outlet down and inward so the entire stream falls into the tote. Tug gently to check the hose stays in place.

## Fill and check the loop

1. Put the tote on a stable table with towels underneath. Fill with fresh water until the pump is fully submerged, leaving room above the waterline for splashes. Keep MARS, the charger, and all plug connections dry.
2. Set the pump to a normal-flow position you can reproduce. Plug it into the GFCI-protected outlet. Check for a steady return stream and splashing around the mount.
3. Unplug the pump before touching the water, moving the plumbing, or adjusting the flow control. Keep the pump submerged whenever it runs. [Pump operating instructions](https://www.homedepot.com/catalog/pdfImages/ce/ced9509f-df69-4c3f-a520-8bc7b81d45ff.pdf)

## Train and rehearse

1. With the pump running steadily at normal flow, power MARS and press **BOOT**. Allow about **90 seconds** for learning and calibration. The documented firmware blinks the blue ESP32 LED while learning and during normal operation. A solid blue LED indicates an alert. [MARS startup instructions](../README.md#current-i2c-hardware-run-protocol-version-2)
2. Leave MARS powered. Unplug the pump, turn the flow control down to a repeatable setting that still gives a visible return stream, and restart the pump. Wait for flow to settle before recording the LED state.
3. Unplug the pump, restore the normal setting, restart, and check the LED once flow settles. Repeat the cycle three times at home. If the LED responds only during a restart, report that as a startup response. Describe steady reduced-flow detection only if it repeats after the flow settles.

## At the table

Train MARS before visitors arrive and keep it powered. If it resets or loses power, repeat baseline training. Introduce the two conditions as **normal flow** and **reduced flow**, and show the return stream and the ESP32 LED. Power down and unplug both devices before draining or packing the tote.

Keep [`img/why-hdc-poster.png`](img/why-hdc-poster.png) open on a laptop beside the tote for the question "why HDC and not a classical model?". The short answer is in the [video script](tech-cup-video-script.md#if-judges-ask-why-hdc-and-not-mahalanobis), and the full numbers are in the [evaluation results](evaluation-results.md#2026-12-10-hdc-against-mahalanobis-on-accuracy-compute-cost-and-memory-errors).
