property reset_check;
    @(posedge clk)
    reset |-> !valid;
endproperty

assert property(reset_check);

property ready_valid_handshake;
    @(posedge clk)
    valid |-> ##1 ready;
endproperty

assert property(ready_valid_handshake);