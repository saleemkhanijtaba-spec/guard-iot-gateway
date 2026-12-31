#!/usr/bin/env bash
# Four-validator Hyperledger Besu network (QBFT, 2 s blocks) on localhost.  usage: testbed.sh BESU_HOME DIR
set -e; B=$1/bin/besu; D=$2; export JAVA_TOOL_OPTIONS= BESU_OPTS="-Xmx700m"; rm -rf $D; mkdir -p $D; cd $D
ACC=$3
cat > cfg.json <<J
{"genesis":{"config":{"chainId":1337,"berlinBlock":0,"londonBlock":0,"shanghaiTime":0,"zeroBaseFee":true,"qbft":{"blockperiodseconds":2,"epochlength":30000,"requesttimeoutseconds":4}},
"nonce":"0x0","timestamp":"0x0","gasLimit":"0x1c9c380","difficulty":"0x1","mixHash":"0x63746963616c2062797a616e74696e65206661756c7420746f6c6572616e6365","coinbase":"0x0000000000000000000000000000000000000000","alloc":{"$ACC":{"balance":"0xffffffffffffffffffff"}}},
"blockchain":{"nodes":{"generate":true,"count":4}}}
J
$B operator generate-blockchain-config --config-file=cfg.json --to=net --private-key-file-name=key >/dev/null 2>&1
keytool -genkeypair -alias rpc -keyalg EC -groupname secp256r1 -dname CN=localhost -ext SAN=dns:localhost,ip:127.0.0.1 -validity 365 -storetype PKCS12 -keystore ks.p12 -storepass changeit 2>/dev/null; echo -n changeit > pw
i=0; EN=""
for k in net/keys/*; do i=$((i+1)); mkdir -p n$i; cp $k/key n$i/key; pub=$(sed 's/^0x//' $k/key.pub); EN="$EN,\"enode://$pub@127.0.0.1:$((30300+i))\""; done
echo "[${EN:1}]" > static.json
cat > start.sh <<J
#!/usr/bin/env bash
i=\$1; cd $D; export JAVA_TOOL_OPTIONS= BESU_OPTS="-Xmx700m"
T=""; [ \$i = 1 ] && T="--rpc-http-tls-enabled --rpc-http-tls-keystore-file=$D/ks.p12 --rpc-http-tls-keystore-password-file=$D/pw"
exec $B --data-path=$D/n\$i --node-private-key-file=$D/n\$i/key --genesis-file=$D/net/genesis.json --p2p-port=\$((30300+i)) --p2p-host=127.0.0.1 --discovery-enabled=false --static-nodes-file=$D/static.json --rpc-http-enabled --rpc-http-host=127.0.0.1 --rpc-http-port=\$((8540+i)) --rpc-http-api=ETH,NET,QBFT --host-allowlist='*' --min-gas-price=0 --profile=ENTERPRISE \$T > $D/n\$i.log 2>&1
J
chmod +x start.sh; for i in 1 2 3 4; do nohup setsid ./start.sh $i >/dev/null 2>&1 & echo $! > $D/pid$i; done
