// Independent pad history. Each tap remembers the controls at sampling time.
wire [15:0] external_value = pads_in ^ in_inv;
wire [15:0] internal_value = {drv_out[15:8], drv_out[7:0] | ~drv_oe} ^ in_inv;
wire [15:0] present = loopback ? internal_value : external_value;
reg [15:0] ago1, ago2, ago3, last_bypass;
always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
        ago1 <= 0;
        ago2 <= 0;
        ago3 <= 0;
        last_bypass <= 0;
    end else begin
        ago1 <= present;
        ago2 <= ago1;
        ago3 <= ago2;
        last_bypass <= sync_bypass;
    end
wire [15:0] direct = (present & sync_bypass) | (ago2 & ~sync_bypass);
wire [15:0] older = (ago1 & last_bypass) | (ago3 & ~last_bypass);
wire [15:0] based = pio_compat[4] ? older : direct;
